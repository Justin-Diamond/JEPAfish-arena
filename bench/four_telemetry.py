"""Build the 23-engine dashboard without starting engines, training or judging.

field_live.py calls build(extend=True) for the expanded tournament. All added
legs, including reused pilots, share the same audit and Stockfish judge tree.

Run .venv/Scripts/python.exe -B bench/four_telemetry.py after each completed leg.
--check re-reads the new replays and compares the saved dashboard without writing.
--final requires all 253 matches and all their 12k-node Stockfish samples.

runs/four-arena/dashboard.json extends four_ratings.build(). rows contain player
totals, matches contain devStats/baseStats, and matches384 is the JEPAfish 384
subset with the candidate as dev. directMatches preserves the five paired tests
and uses the named contrast's orientation, including Large minus JEPAfish 384.
games and moves count played decisions independently of judging progress. n counts
sampled decisions, judgedGames counts games in fully judged legs. acplComplete
refers to played games only. final still describes the tournament schedule.
dashboardComplete requires both the schedule and judging to be complete.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import four_ratings as ratings
import four_arena as arena
from acpl import OPTIONS, hash_file, metrics
from compile_championship import engine_row, mb, read, telemetry
from dozen_ratings import BIG, ROOT, renamed
from expanded import fingerprint
from expanded_results import judge
from round_robin import player_games

RUNS = ROOT / "runs"
DEST = arena.OUT / "dashboard.json"
SIDES = ("dev", "base")
PERFORMANCE = (
    "depth", "seldepth", "nodes", "nps", "ms", "plies", "moves", "horizon", "forecasts",
    "acpl", "n", "bestPct", "ge50Pct", "ge100Pct", "ge200Pct", "medianCp", "acplCI",
)
FOOTPRINT = ("group", "parameters", "weightMB", "mb", "peakMiB", "source", "notes")


def public(name):
    return ratings.display(renamed(name))


def directory(leg):
    if leg["origin"] == "new":
        return arena.OUT / "judge"
    return RUNS / ("rival-judge" if leg["dev"] in arena.FIELD else "million-judge")


def readings(trial, folder, scored, saved, cache):
    """Keep the original audited caches read-only. Reuse new immutable matches by ID and hash."""
    test = trial["results"]["id"]
    if folder != arena.OUT / "judge":
        return read(folder / f"telemetry-{test}.json")
    digest = hash_file(RUNS / f"match-{test}.json")
    entry = saved.get(str(test), {})
    if entry.get("matchSHA256") != digest:
        replay_hash = sha256()

        def inspect(num, raw, replay):
            assert (replay["testId"], replay["gameNumber"]) == (test, num)
            replay_hash.update(sha256(raw).hexdigest().encode())

        # The legacy helper always writes a cache file. Only keep the counters
        # and digests in the atomic dashboard snapshot, never in the judge tree.
        with TemporaryDirectory() as tmp:
            counters = telemetry(test, trial, Path(tmp), inspect_replay=inspect)
        entry = dict(matchSHA256=digest, replaysSHA256=replay_hash.hexdigest(), totals=counters)
    if scored:
        assert entry["replaysSHA256"] == scored["inputs"]["replays_sha256"], test
    cache[str(test)] = entry
    return entry["totals"]


def summary(counts, accuracy, judged):
    # Use exactly the championship's ratios, missing-data rules and rounding.
    blank = dict(games=0, wins=0, draws=0, losses=0)
    data = engine_row("", "", counts, blank, accuracy, (None, None, None, "", ""), None, {}, None)
    out = {key: data[key] for key in PERFORMANCE}
    out.update(wallNS=counts["wallNS"], wall=round(counts["wallNS"] / 1e9, 6),
               judgedGames=judged, acplComplete=bool(judged and judged == counts["games"]))
    return out


def footprint(name, published):
    if name == ratings.LIMITED:
        stats = footprint("Stockfish 19", published)
        stats.update(peakMiB=None, notes="Same Stockfish 19 binary and weights. UCI_LimitStrength is on and UCI_Elo is set to 2,400. Arena Elo is fitted from its games.")
        return stats
    if name == ratings.CLASSICAL:
        engine = ROOT / "engine/classical384.exe"
        return dict(group="Classical", parameters=0, weightMB=0,
                    mb=mb(engine.stat().st_size) if engine.is_file() else None, peakMiB=None,
                    source="engine/classical384.py",
                    notes="Material and piece placement rules with alpha-beta search and a fixed "
                          "40 cp aspiration window. No neural network, model file or training.")
    if name == ratings.SUPER_BENCHMARK:
        model = arena.NETS[ratings.STANDARD]
        size = (ROOT / model).stat().st_size
        return dict(group="Control", parameters=148033, weightMB=mb(size),
                    mb=mb(size + (ROOT / "engine/super384.exe").stat().st_size), peakMiB=None,
                    source=model, notes="The million-game Benchmark NNUE weights with a fixed 40 cp "
                                        "aspiration window and no forecast predictor.")
    if name in (ratings.SEARCHLESS, ratings.ORACLE):
        oracle = name == ratings.ORACLE
        model = "models/oracle384/live.nnue" if oracle else arena.NETS[BIG]
        engine = "engine/oracle384.exe" if oracle else "engine/searchless384.exe"
        size = (ROOT / model).stat().st_size
        if oracle:
            size += (ROOT / (model + ".pred")).stat().st_size
        note = ("Scores each legal successor with six forecasts spanning two to twelve plies."
                if oracle else "Scores each legal successor once with the current evaluator.")
        return dict(group="Policy", parameters=198017 if oracle else 148033, weightMB=mb(size),
                    mb=mb(size + (ROOT / engine).stat().st_size), peakMiB=None,
                    source=model, notes=note + " No reply search. Search depth and nodes are zero.")
    if name in (ratings.SUPER, ratings.SUPER_BLIND):
        blind = name == ratings.SUPER_BLIND
        model = "models/super-blind384/live.nnue" if blind else "models/super384/live.nnue"
        size = sum((ROOT / (model + suffix)).stat().st_size for suffix in ("", ".pred"))
        note = "One four-ply forecast per move to set aspiration windows."
        if blind:
            note += " The evaluator and predictor were trained without concept labels."
        return dict(group="Candidate", parameters=197633, weightMB=mb(size),
                    mb=mb(size + (ROOT / "engine/super384.exe").stat().st_size), peakMiB=None,
                    source=model, notes=note)
    if name==ratings.LEWM:
        return dict(group="Policy",parameters=27678656,weightMB=mb(203583107),mb=mb(203583107),
                    peakMiB=None,source="bench/lewm/README.md",notes="Full checkpoint size excluding Python and dependencies. Active policy parameters only.")
    if name in published:
        return {k: published[name][k] for k in FOOTPRINT}
    model = ROOT / arena.NETS[name]
    ready = arena.ready(name)
    size = model.stat().st_size if ready else None
    large = name == arena.LARGE
    binary = ROOT / (arena.LARGE_ENGINE if large else arena.ENGINE)
    return dict(group="Candidate" if name in (BIG, arena.LARGE) else "Control",
                parameters=(400921 if large else 148033) if ready else None, weightMB=mb(size),
                mb=mb(size + binary.stat().st_size) if ready and binary.is_file() else None,
                peakMiB=None, source=arena.NETS[name],
                notes=f"{1040 if large else 384} activations, tuned search and no live predictor.")


def attach(leg, hashes, totals, samples, saved, cache):
    test = leg["id"]
    trial = arena.read_manifest(RUNS / f"match-{test}.json")
    assert [ratings.display(n) for n in ratings.pool_key(trial)] == [leg[s] for s in SIDES]
    folder = directory(leg)
    scored, verified = judge(trial, hashes, False, folder)
    if leg["origin"] == "historical":
        assert scored and verified, test
    logs = readings(trial, folder, scored, saved, cache)
    records = scored.get("records", [])
    if scored:
        assert [g["game"] for g in records] == list(range(1, 101)), test
        assert [g["opening"] for g in records] == [op for op in trial["openings"] for _ in SIDES], test
        assert scored["inputs"]["method"]["options"] == OPTIONS, test
    for side in SIDES:
        name = leg[side]
        raw = Counter(logs[side])
        assert raw["games"] == leg["games"] and raw["moves"] > 0, test
        assert raw["wallNS"] == sum(p[side + "_wall_ns"] for p in trial["pairs"]), test
        totals[name].update(raw)
        samples[name].extend(player_games(records, side))
        leg[side + "Stats"] = summary(raw, scored.get(side, {}), len(records))
    leg.update(verified=verified, acplComplete=bool(scored))


def direct_stats(direct, leg):
    """The four 384s are dev in their games with Large. Match the reported WDL."""
    assert {direct["dev"], direct["base"]} == {leg["dev"], leg["base"]}
    left, right = ("dev", "base") if leg["dev"] == direct["dev"] else ("base", "dev")
    assert direct["w"] == leg["w" if left == "dev" else "l"]
    direct.update(devStats=leg[left + "Stats"], baseStats=leg[right + "Stats"],
                  verified=leg["verified"], acplComplete=leg["acplComplete"])


def build(saved=None,extend=False):
    data = ratings.build(extend)
    published = {public(row["name"]): row for row in read(ROOT / "championship.json")["rows"]}
    sf = "Stockfish 19"
    hashes = {sf: {"base": fingerprint(ROOT / ".rivals" / arena.FIELD[sf])}}
    totals, samples = defaultdict(Counter), defaultdict(list)
    cache = {}
    legs = data["matches"]
    # Preserve historical insertion order of opening clusters for the bootstrap.
    ordered = sorted(legs, key=lambda m: (m["origin"] == "new", m["dev"] in arena.FIELD, m["id"]))
    for leg in ordered:
        attach(leg, hashes, totals, samples, saved or {}, cache)
    for row in data["rows"]:
        name = row["name"]
        counts, games = totals[name], samples[name]
        assert row["games"] == counts["games"] >= len(games), name
        accuracy = metrics(games, "dev", name) if games else {}
        row.update(footprint(name, published))
        row.update(summary(counts, accuracy, len(games)))
        if not extend and name in published and row["games"] == published[name]["games"]:
            for key in PERFORMANCE:
                assert row[key] == published[name][key], (name, key, row[key], published[name][key])
    by_id = {m["id"]: m for m in legs}
    for direct in data["directMatches"].values():
        if direct:
            direct_stats(direct, by_id[direct["id"]])
    data["matches384"] = [m for m in legs if BIG in (m["dev"],m["base"])]
    judged = sum(m["games"] for m in legs if m["acplComplete"])
    assert sum(r["judgedGames"] for r in data["rows"]) == 2 * judged
    data["counts"].update(judgedGames=judged, judgedPairings=judged // 100,
                          sampledDecisions=sum(r["n"] or 0 for r in data["rows"]))
    data["acplComplete"] = judged == data["counts"]["games"]
    data["dashboardComplete"] = data["poolComplete"] and data["acplComplete"] and all(
        m["verified"] for m in legs
    )
    data["replayCache"] = cache
    data["methods"].update(
        telemetry="Depth, selective depth and nodes are per reported move. Moves exclude opening book plies. Plies include the book. Wall is total seconds, wallNS total nanoseconds and ms mean wall milliseconds per move including engine communication. NPS uses total nodes divided by wall time when all moves report nodes.",
        acpl="Stockfish 19 at 12,000 nodes, one thread, 16 MiB hash. Up to one early and one late eligible move per side per game. Loss capped at 1,000 cp. ACPL pools sampled decisions from completed judge files. The 95% interval resamples opening clusters 2,000 times. n counts decisions and judgedGames counts games. Partial rows can have fewer judged games than played games.",
        size="MB uses decimal units. New parameter counts cover trainable evaluator weights. Weight MB also includes eight fixed readout rows and their offsets. Deployment MB adds the engine binary. Historical sizes and peak memory are from championship.json. Unmeasured entries remain null.",
    )
    if extend:
        data["methods"]["size"] += (
            " Super JEPAfish and Super Blind JEPAfish each include the 49,600 parameters"
            " and stored weights of their active predictor. Oracle JEPAfish includes"
            " 49,984 parameters in its shared six-horizon predictor."
            " Classical Benchmark uses only its executable and has zero neural parameters."
        )
        data["methods"]["telemetry"] += (
            " Searchless and Oracle score legal successor boards without searching replies."
            " Their zero search depths and nodes exclude that candidate scoring work."
        )
    return data


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without optimization to enable data checks")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    saved = read(DEST).get("replayCache") if DEST.exists() and not args.check else None
    data = build(saved)
    if args.final and not data["dashboardComplete"]:
        parser.error("The round robin or Stockfish judging remains incomplete")
    payload = (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if args.check:
        if DEST.read_bytes() != payload:
            raise ValueError("Saved dashboard differs from completed matches or judge files")
    else:
        DEST.parent.mkdir(exist_ok=True)
        tmp = DEST.with_suffix(".json.tmp")
        tmp.write_bytes(payload)
        tmp.replace(DEST)
    print(data["counts"])
