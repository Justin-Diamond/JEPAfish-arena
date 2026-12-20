"""Finalize a balanced OpenBench round robin and its compact public archive."""

from collections import Counter
from pathlib import Path
import argparse
import json

from acpl import metrics
from championship import FIELD, LADDER, ROOT
from compile_championship import engine_row, match_row, sweep_bound, telemetry
from expanded import CONTROL, FISH, OUT, PLAYERS, RUNS, STUDY, rival_matches
from expanded_results import DIRECT
from expanded_results import (
    NOTES, archive, check, completed, footprint, judge, measurements, paired_field,
    ratings, validate, verified_readings,
)
from rr_ratings import estimate
from standings import render

NAMES = [FISH, CONTROL, *FIELD]
RIVAL_DIR = RUNS / "rival-judge"
EXPECTED = {(a,b) for i,a in enumerate(NAMES) for b in NAMES[i+1:]}
PER_PLAYER = (len(NAMES)-1)*100
GAMES = len(EXPECTED)*100


def group(name):
    if name in LADDER:
        return "Reference"
    return {FISH: "Candidate", CONTROL: "Benchmark"}.get(name, "External")


def check_external(t, hashes):
    """Check the full executable/network identity against the corresponding two-model runs."""
    result = t["results"]
    for side in ("dev", "base"):
        name = result[side]
        actual = {"base" + k[len(side):]: v for k, v in t["sha256"].items() if k.startswith(side)}
        check(hashes.setdefault(name, actual) == actual, f"Different {name} files in #{result['id']}")
    pairs = t["pairs"]
    check([p["opening"] for p in pairs] == t["openings"] and len(set(t["openings"])) == 50,
          f"Bad pairing in #{result['id']}")
    outcomes = Counter(n for p in pairs for n in p["dev_points"])
    check([outcomes[n] for n in [1, .5, 0]] == [result[k] for k in ("wins", "draws", "losses")],
          f"Wrong score for #{result['id']}")
    bins = Counter(2*sum(p["dev_points"]) for p in pairs)
    check([bins[n] for n in range(5)] == result["penta"], "Bad OpenBench histogram")


def player_games(records, side):
    """Orient sampled decisions to one player before aggregating over the entire field."""
    for game in records:
        yield dict(opening=game["opening"], eligible={"dev":game["eligible"][side]},
                   samples=[dict(s, side="dev") for s in game["samples"] if s["side"] == side])


def build(strict=False):
    trials = completed()
    hashes = validate(trials, strict)
    shared, memory = measurements(hashes, strict)
    calibration = ratings(trials)
    for _, t in rival_matches():
        check_external(t, hashes)
        trials[t["results"]["dev"], t["results"]["base"]] = t
    roster = {k for k in trials if k[1] not in LADDER}
    check(roster.issubset(EXPECTED), "Unexpected opponents")
    if strict:
        check(roster == EXPECTED, f"Missing pairs {EXPECTED - roster}")
    complete = roster == EXPECTED and len(trials) == len(EXPECTED)+len(PLAYERS)*len(LADDER)
    elo = estimate(trials, NAMES, LADDER, DIRECT) if complete else {}
    calibrations, pack = [], {} if strict else None
    totals = {p:Counter() for p in NAMES}
    stats = {p:Counter() for p in NAMES}
    samples = {p:[] for p in NAMES}
    legs = {p:[] for p in NAMES}
    for (dev, base), trial in trials.items():
        res = trial["results"]
        directory = RIVAL_DIR if dev in FIELD else OUT
        scored, ok = judge(trial, hashes, strict, directory)
        logs = (verified_readings(trial, scored, pack, directory) if strict
                else telemetry(res["id"], trial, directory))
        own, opp = Counter(logs["dev"]), Counter(logs["base"])
        check(min(own["moves"],opp["moves"]) > 0, "Missing telemetry")
        for name, counts in [(dev,own),(base,opp)]:
            if name == FISH:
                check(sum(counts[f"h{i}"] for i in (4,6,8)) == counts["moves"], "Missing forecast")
            else:
                check(not counts["predictions"], "Unexpected predictor")
        points = Counter({key:res[key] for key in ("games","wins","draws","losses")})
        inverse = Counter(points)
        inverse["wins"], inverse["losses"] = points["losses"], points["wins"]
        rival = engine_row(base, group(base), opp, inverse, scored.get("base", {}),
                           footprint(base, group(base)), None, {}, None, dev)
        leg = match_row(res, rival, own, scored, ok)
        limit = sweep_bound(res["games"]) if res["games"] in (res["wins"],res["losses"]) else None
        leg.update(dev=dev,n=scored.get("dev", {}).get("n"),oppN=rival["n"],
                   depth=round(own["depth"]/own["depthN"],2) if own["depthN"] else None,
                   oppDepth=rival["depth"],
                   sweepBound=(limit if res["wins"] else -limit) if limit else None)
        if base in LADDER:
            leg["url"] = None
            calibrations.append(leg)
            continue
        legs[dev].append(leg)
        for side,name,counts,score in [("dev",dev,own,points),("base",base,opp,inverse)]:
            totals[name].update(score)
            stats[name].update(counts)
            samples[name].extend(player_games(scored.get("records",[]),side))
    rows = []
    for name in NAMES:
        total = totals[name]
        accuracy = {}
        if total["games"] and total["games"] == len(samples[name]):
            accuracy = metrics(samples[name],"dev",name)
        row = engine_row(name, group(name), stats[name], total, accuracy, footprint(name,group(name)),
                         elo.get(name), shared.get("engines",{}).get(name,{}), memory.get(name), "the field")
        check(row["w"] + row["d"] + row["l"] == row["games"], "Score total mismatch")
        if strict:
            check(row["games"] == PER_PLAYER and row["n"] and row["mb"] and row["commonN"] == 48,
                  f"Incomplete evidence for {name}")
        row["sweepBound"] = None
        rows.append(row)
    for rank, row in enumerate(sorted(rows, key=lambda r: (-(r["elo"] or 0), r["name"])), 1):
        row["rank"] = rank if complete else None
    counts = dict(games=len(roster)*100, fieldGames=(len(roster)-int(DIRECT in trials))*100,
                  directGames=100*int(DIRECT in trials), calibrationGames=len(calibrations)*100,
                  pairings=len(roster))
    if strict:
        check(sum(r["w"] for r in rows) == sum(r["l"] for r in rows), "Unbalanced wins and losses")
        check(counts["games"] == GAMES and counts["calibrationGames"] == 800, "Incomplete tournament")
    notes = [
        f"The round robin gives each engine 100 games against each of the other {len(NAMES)-1} players. Standings cover {PER_PLAYER:,} games per engine. The JEPAfish record table shows each opponent from JEPAfish’s perspective.",
        "We fit one Bradley–Terry rating per engine using wins plus half the draws. We spread one extra draw per player across all opponents for this estimate only. It keeps ratings finite near sweeps. Game totals and head-to-head scores use observed results.",
        f"We anchor the average rating of JEPAfish and Benchmark NNUE to the mean of their independent Stockfish 19 calibrations. Each played 100 games at each of four UCI settings. These 800 games are separate from the {GAMES:,} tournament games. Ratings apply to this machine and time control.",
        "The 95% intervals resample complete opening pairs 5,000 times with the same draws across pairings and calibrations. The direct match between local models has its own book and is resampled separately. Direct Elo differences use OpenBench's paired intervals. A sweep has no finite head-to-head estimate.",
        *NOTES[3:],
    ]
    data = dict(title="JEPAfish | OpenBench round robin", final=strict, notes=notes,
                rows=rows, matches=legs[FISH], benchmarkMatches=legs[CONTROL],
                rivalMatches=[m for p in FIELD for m in legs[p]], calibrations=calibrations,
                independentCalibration={p:calibration.get(p) for p in PLAYERS},
                pairedField=paired_field(trials), counts=counts,
                horizons={str(i):stats[FISH][f"h{i}"] for i in (4,6,8)}, biasMoves=stats[FISH]["bias"],
                trainingGames=1000000 if STUDY == "million" else 298000)
    return data, shared, pack


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=RUNS / (STUDY+"-rr"))
    args = parser.parse_args()
    out = args.out_dir.resolve()
    check(out != ROOT or args.final, "A partial leaderboard cannot replace the official report")
    out.mkdir(parents=True, exist_ok=True)
    data, shared, pack = build(args.final)
    snap = json.dumps(data,indent=2,allow_nan=False)+"\n"
    if args.final:
        temp = out / "Championship-Games.zip.tmp"
        archive(temp,data,shared,pack,snap)
        temp.replace(out / "Championship-Games.zip")
    (out / "championship.json").write_text(snap,encoding="utf8")
    (out / "Championship.html").write_text(render(data),encoding="utf8")
    print(data["counts"], data["independentCalibration"], flush=True)
