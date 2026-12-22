"""Offline audit of the isolated 60+0.6 JEPAfish vs fixed-window experiment.

Run python bench/ltc_retry_stats.py after all 50 opening pairs arrive.
Use --partial for a provisional snapshot or --check to verify a prior export.
This command never starts an engine, submits games or publishes a leaderboard.
"""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import chess.pgn
from audit import check
from ltc_cloud_import import check_pair
from ltc_retry_match import LEG, PAIRS, settings
from openbench_local import ROOT, digest
import run
import super_confirm as speed
import numpy as np

OUT = ROOT / "runs/arena-ltc-retry"
FIELDS = speed.FIELDS
SIDES = speed.SIDES
COLORS = speed.COLORS
TOTALS = ("moves", "wallNS", *FIELDS, "movesWithRetries", "movesWithAttempts",
          "movesWithSeveralRetries", "window20", "window40", "window60", "changedWindow", "flags")


def protocol():
    """Pin both paths to the same production assets used by the 500 speed games."""
    opts = settings()
    expected = vars(speed.settings("time"))
    expected.update(book=speed.PRIOR, games=100, jobs=5, dev_label="JEPAfish", movetime=None,
                    tc="60+0.6", base_tc="60+0.6", clock="60+0.6", initial_ns=60_000_000_000,
                    inc_ns=600_000_000, time_margin_ns=250_000_000)
    check(vars(opts) == expected and (LEG, PAIRS) == (351, 50), "Unexpected paired protocol")
    cfg = {k:v.name if isinstance(v, Path) else v for k,v in vars(opts).items()}
    hashes = dict(engine=digest(opts.engine), book=digest(opts.book))
    for side in SIDES:
        model = getattr(opts, side + "_model")
        hashes[side] = digest(model)
        hashes[side + "_pred"] = digest(model.with_suffix(".nnue.pred"))
    original = speed.read(ROOT / "runs/match-556.json")
    check(hashes == original["sha256"], "Different engine, evaluator, predictor or opening book")
    openings = run.schedule(opts)
    check([title for title, _ in openings] == original["openings"] and len(openings) == PAIRS,
          "The openings differ from the paired 100-game speed subset")
    return cfg, hashes, openings


def observe(entry, side, totals):
    for key in (*FIELDS, "windowCp", "wallNs"):
        check(type(entry[key]) is int and entry[key] >= 0, f"Invalid {side} {key}")
    check(entry["failLow"] + entry["failHigh"] == entry["retries"] <= entry["attempts"],
          "Inconsistent search counters")
    check(not entry.get("forecastBiasCp") and len(entry["blendCp"]) == 3, "Unexpected score adjustment")
    if side == "base":
        check(entry["mode"] == "fixed" and entry["windowCp"] == 40 and entry["predictions"] == 0
              and entry.get("horizon") is None and entry["driftMse"] is None,
              "Expected the fixed 40 cp half-window without live predictions")
    else:
        # check_pair also validates the MSE-to-width rule on every live move.
        check(entry["mode"] == "super" and entry["predictions"] == 1 and entry["horizon"] == 4,
              "Expected one four-ply prediction")
    totals["moves"] += 1
    totals["wallNS"] += entry["wallNs"]
    for key in FIELDS:
        totals[key] += entry[key]
    count_turns(entry, totals)


def count_turns(entry, totals):
    """Separate the number of retries from the number of turns affected."""
    totals["movesWithAttempts"] += int(entry["attempts"] > 0)
    totals["movesWithRetries"] += int(entry["retries"] > 0)
    totals["movesWithSeveralRetries"] += int(entry["retries"] > 1)
    if entry["attempts"]:
        totals["window" + str(entry["windowCp"])] += 1
        totals["changedWindow"] += int(entry["windowCp"] != 40)


def observation(data, index, opening, cfg, hashes, leg=LEG):
    check(data["config"] == cfg, "Wrong clock, modes, job count or engine settings")
    check_pair(data, leg, index, opening, cfg, hashes)
    title, start = opening
    pair = dict(index=index, opening=title, points=[s/2 for s in data["scores"]])
    for side in SIDES:
        pair[side] = Counter()
        for color in COLORS:
            pair[side+color] = Counter(wallNS=0)
    starting_evals = []
    for reversal, game in enumerate(data["games"]):
        frames = game["frames"]
        for ply in range(start.ply(), len(frames)-1):
            color = ply % 2
            side = SIDES[color ^ reversal]
            entry = frames[ply]["engines"][color]
            if ply == start.ply():
                starting_evals.append((entry["current"], entry["blendCp"]))
            observe(entry, side, pair[side+COLORS[color]])
        if "flag" in frames[-1]:
            flag = frames[-1]["flag"]
            pair[flag["side"] + COLORS[(len(frames)-1) % 2]]["flags"] += 1
    if len(starting_evals) == 2:
        check(starting_evals[0] == starting_evals[1], "Static scores differ on the same opening position")
    pair["equalRoot"] = len(starting_evals) == 2
    for side in SIDES:
        for color in COLORS:
            pair[side].update(pair[side+color])
        for raw, key in (("wall_ns","wallNS"),("moves","moves"),("uci_ms","timeMs"),("nodes","nodes"),
                         ("depth_sum","depth"),("flags","flags")):
            check(data["stats"][side+"_"+raw] == pair[side][key], "Pair counters disagree")
    return pair


def divide(a, b):
    return np.divide(a, b, out=np.full_like(a, np.nan, dtype=float), where=b != 0)


def estimate(samples):
    """Index zero holds the original fit. Keep undefined ratios explicitly null."""
    x = samples[1:]
    valid = x[np.isfinite(x)]
    bounds = np.quantile(valid, [.025, .975]).round(6).tolist() if len(valid) == len(x) else [None, None]
    return dict(estimate=round(float(samples[0]), 6) if np.isfinite(samples[0]) else None,
                interval95=bounds, validResamples=len(valid))


def draw_indices(groups):
    rng = np.random.default_rng(speed.SEED)
    indices = []
    offset = 0
    for group in groups:
        n = len(group)
        indices.append(rng.integers(offset, offset+n, size=(speed.DRAWS,n)))
        offset += n
    return np.vstack([np.arange(offset), np.hstack(indices)])


def summarize(groups, ids=None, contrast=None):
    """Sum counts before division and use identical opening draws for both sides."""
    pairs = [p for group in groups for p in group]
    if ids is None:
        ids = draw_indices(groups)
    points = np.array([p["points"] for p in pairs])
    pct = 100*points[ids].mean(axis=(1,2))
    result = speed.summarize(pairs)
    result["scorePct95"] = estimate(pct)["interval95"]
    for i,color in enumerate(COLORS):
        result["byColor"][color]["scorePct95"] = estimate(100*points[ids,i].mean(axis=1))["interval95"]
    samples = {}
    result["totals"] = {}
    for side in SIDES:
        totals = {k:np.array([p[side][k] for p in pairs], dtype=np.int64)[ids].sum(1) for k in TOTALS}
        result["totals"][side] = {k:int(v[0]) for k,v in totals.items()}
        values = {key:divide(totals[key],totals["moves"]) for key in FIELDS}
        values.update(ms=divide(totals["wallNS"],totals["moves"])/1e6,
                      nps=divide(totals["nodes"],totals["wallNS"])*1e9,
                      retryPctOfAttempts=100*divide(totals["retries"],totals["attempts"]))
        for key in ("movesWithRetries", "movesWithSeveralRetries", "movesWithAttempts", "changedWindow"):
            values[key+"Pct"] = 100*divide(totals[key],totals["moves"])
        samples[side] = values
    result["pooled"] = {side:{key:estimate(v) for key,v in values.items()} for side,values in samples.items()}
    result["pairedDifferences"] = {}
    for k, live in samples["dev"].items():
        diff = estimate(live - samples["base"][k])
        result["pairedDifferences"][k] = dict(delta=diff["estimate"], interval95=diff["interval95"])
    ratio = divide(samples["dev"]["retries"], samples["base"]["retries"])
    result["retryRateRatio"] = estimate(ratio)
    result["retryReductionPct"] = estimate(100*(1-ratio))
    if contrast is not None:
        live, fixed = samples["dev"], samples["base"]
        contrast.update(retryReductionPct=100*(1-ratio),
                        retriesSavedPerMove=fixed["retries"]-live["retries"],
                        turnsWithRetriesSavedPp=fixed["movesWithRetriesPct"]-live["movesWithRetriesPct"],
                        scorePct=pct)
    return result


def verify_speed_start(replay, opening, reverse):
    """Check the full sequence before the first search, including repetition history."""
    title, board = opening
    game = chess.pgn.read_game(io.StringIO(replay["pgn"]))
    check(game is not None and not game.errors, "Invalid archived 20 ms PGN")
    h = game.headers
    players = ("Super JEPAfish", "Fixed window")
    check((h["White"], h["Black"]) == (players[reverse], players[1-reverse])
          and h["Opening"] == title and h["SearchLimit"] == "MT=20", "Wrong speed opening or player")
    check(game.board().fen() == board.root().fen()
          and list(game.mainline_moves())[:board.ply()] == board.move_stack,
          f"Different opening history for {title}")
    first = next((i for i, f in enumerate(replay["frames"]) if any(f["engines"])), None)
    check(first == board.ply(), f"Different first search ply for {title}")


def previous(openings):
    """Keep the 500 speed games separate and verify reproduction of the old analysis."""
    reference = speed.read(speed.OUT)["results"]["time"]
    groups = []
    for key, original in (("originalId",True), ("confirmationId",False)):
        mid = reference[key]
        match = speed.read(ROOT / f"runs/match-{mid}.json")
        speed.validate(match, "time", original)
        if original:
            check(mid == 556 and match["config"]["jobs"] == 3, "Wrong paired speed reference")
        rows = speed.observations(match, original)
        # The prior script counted retries but did not count affected turns.
        for i, pair in enumerate(rows):
            for reverse in (0,1):
                replay = speed.read(ROOT / f"runs/replays/{mid}-{2*i+1+reverse}.json")
                if original:
                    verify_speed_start(replay, openings[i], reverse)
                for ply, frame in enumerate(replay["frames"][:-1]):
                    entry = frame["engines"][ply % 2]
                    if entry:
                        count_turns(entry, pair[SIDES[(ply % 2) ^ reverse]])
        groups.append(rows)
    baseline = summarize(groups)
    for key in ("games", "wins", "draws", "losses", "scorePct", "scorePct95", "devStats", "baseStats"):
        check(baseline[key] == reference["combined"][key], f"20 ms cross-check failed for {key}")
    check([len(g) for g in groups] == [50,200] and
          len({p["opening"] for group in groups for p in group}) == 250, "Wrong speed strata")
    return (dict(matches=[reference["originalId"],reference["confirmationId"]],
                 original50=summarize([groups[0]]), combined=baseline), groups[0])


def paired_clocks(current, original):
    """Pair Live/Fixed matches across clocks by the exact shared openings."""
    matched = [original[p["index"]] for p in current]
    check(len({p["opening"] for p in current}) == len(current)
          and all(p["opening"] == s["opening"] for p,s in zip(current,matched)),
          "Mismatched paired clocks")
    ids = draw_indices([current])
    long, short = {}, {}
    result = summarize([current], ids, long)
    speed_result = summarize([matched], ids, short)
    comparison = dict(
        openings=len(current), gamesPerClock=2*len(current), speedMatch=556, speedJobs=3,
        longJobs=5, otherSpeedOpeningsExcluded=200, complete=len(current)==50,
        matched20ms=dict(**speed.record([v for p in matched for v in p["points"]]),
                         liveRetriesPerMove=speed_result["pooled"]["dev"]["retries"],
                         fixedRetriesPerMove=speed_result["pooled"]["base"]["retries"],
                         retryReductionPct=speed_result["retryReductionPct"]),
        matched60s=dict(**speed.record([v for p in current for v in p["points"]]),
                        liveRetriesPerMove=result["pooled"]["dev"]["retries"],
                        fixedRetriesPerMove=result["pooled"]["base"]["retries"],
                        retryReductionPct=result["retryReductionPct"]),
        retryReductionDeltaPp=estimate(long["retryReductionPct"]-short["retryReductionPct"]),
        retriesSavedDeltaPerMove=estimate(long["retriesSavedPerMove"]-short["retriesSavedPerMove"]),
        turnsWithRetriesSavedDeltaPp=estimate(long["turnsWithRetriesSavedPp"]-short["turnsWithRetriesSavedPp"]),
        scoreDeltaPp=estimate(long["scorePct"]-short["scorePct"]),
        method=("Each resample draws the same openings for both clocks and retains both colors. "
                "Differences subtract the 20 ms value from the 60+0.6 value. Positive savings favor live "
                "prediction. Percentage reduction is 100 times one minus the live-to-fixed ratio of pooled "
                "retries per accepted move. A positive delta means larger savings at 60+0.6. "
                "The comparison pairs opening histories, not later positions. Parallel load also changed."))
    return result, comparison


def write(path, data, compare):
    if compare:
        check(path.read_bytes() == data, f"Mismatch in {path.name}")
    else:
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)


def audit(folder=OUT, partial=False, compare=False):
    if not __debug__:
        raise RuntimeError("Use Python with assertions enabled")
    cfg, hashes, openings = protocol()
    files = {f.name:f for f in (folder/"incoming").glob("*.json")}
    expected = {f"{LEG}-{i}.json" for i in range(PAIRS)}
    check(set(files) <= expected, "Unexpected inputs in the isolated incoming directory")
    complete = set(files) == expected
    check(complete or (partial and files), f"Have {len(files)}/{PAIRS} opening pairs. No export produced.")
    pairs, games, rows, sources = [], [], [], {}
    for i, opening in enumerate(openings):
        path = files.get(f"{LEG}-{i}.json")
        if not path:
            continue
        try:
            data = speed.read(path)
            json.dumps(data, allow_nan=False)
            pair = observation(data, i, opening, cfg, hashes)
        except Exception as exc:
            raise ValueError(f"{path.name} failed validation: {exc}") from exc
        sources[path.name] = digest(path)
        pairs.append(pair)
        games.extend(g["pgn"].strip() for g in data["games"])
        rows.append(dict(index=i, opening=opening[0], whiteRound=2*i+1, blackRound=2*i+2,
                         whitePoints=pair["points"][0], blackPoints=pair["points"][1],
                         **{side+"_"+k:pair[side][k] for side in SIDES for k in TOTALS}))
    historical, original = previous(openings)
    result, comparison = paired_clocks(pairs, original)
    for p, row in zip(pairs,rows):
        earlier = original[p["index"]]
        row.update(speedMatch=556, speedWhitePoints=earlier["points"][0], speedBlackPoints=earlier["points"][1],
                   **{"speed_"+s+"_"+k:earlier[s][k] for s in SIDES for k in ("moves","retries","movesWithRetries")})
    result.update(complete=complete, openings=len(pairs), expectedOpenings=PAIRS, protocol=cfg, sha256=hashes,
                  equalRootChecks=sum(p["equalRoot"] for p in pairs), inputSHA256=sources,
                  seed=speed.SEED, resamples=speed.DRAWS, separate20ms=historical, pairedClocks=comparison,
                  methods=[
                      "Local Ryzen 7 2700X, five parallel jobs. This independent comparison stays outside the leaderboard. PGN events carry the local worker ID.",
                      "Both sides use the same executable, weights and static scoring. JEPAfish (dev) forecasts once per turn. Fixed window (base) skips the live prediction and uses a 40 cp half-window.",
                      "W/D/L and colors refer to JEPAfish. A paired difference subtracts Fixed from JEPAfish. A positive reduction means fewer retries per move.",
                      "Rates divide total counts by total accepted moves for each player. A move can retry several times. Window counts include only turns with a narrow search attempt.",
                      "ms measures elapsed wall time per accepted move including communication. timeMs uses engine reports. A flag ends the game without counting the rejected move.",
                      "Both colors stay together in 5,000 paired opening resamples. Percentile intervals cover variation across openings. Undefined ratios or intervals are null.",
                      "The 20 ms comparison resamples the original 50 and new 200 openings separately. It contributes no games to the 60+0.6 estimate."])
    prefix = "" if complete else "provisional-"
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    write(folder/(prefix+"openings.csv"), output.getvalue().encode(), compare)
    write(folder/(prefix+"JEPAfish-vs-Fixed-60+0.6.pgn"), ("\n\n".join(games)+"\n").encode(), compare)
    write(folder/(prefix+"stats.json"), (json.dumps(result, indent=2, allow_nan=False)+"\n").encode(), compare)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        result = audit(partial=args.partial, compare=args.check)
    except ValueError as exc:
        parser.error(str(exc))
    print("Complete" if result["complete"] else "Provisional", result["games"], "games",
          "W/D/L", result["wins"], result["draws"], result["losses"], result["scorePct"], "%")
    print("Retries per move", result["devStats"]["retries"], "vs", result["baseStats"]["retries"])
    print("Relative reduction (%)", result["retryReductionPct"])
    print("Change in reduction vs 20 ms (pp)", result["pairedClocks"]["retryReductionDeltaPp"])
