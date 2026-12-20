"""Summarize completed local OpenBench trials for one convolutional evaluator.

Run after the PGN audits, e.g. python bench/conv_rating.py 356 357 --prefix frozen.
Only the supplied IDs are read. This never modifies the championship or starts tests.
"""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from openbench_local import ROOT, digest
from strength import Elo, REPS, SEED, fit

RUNS = ROOT / "runs"
OUT = RUNS / "conv-pilot"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def candidate(trial):
    cfg, sha = trial["config"], trial["sha256"]
    require(cfg["dev_mode"] == "external" and cfg.get("dev_engine"), "Expected an external candidate")
    options = dict(cfg["dev_config"])
    exe = Path(cfg["dev_engine"])
    # run.py logs the file hash even if the worker uses the UCI default.
    default = "jepa-conv.jpc" if cfg.get("dev_uci", {}).get("name") == "JEPAfish Conv" else ""
    weights = Path(options.pop("EvalFile", default))
    require(weights.suffix.lower() in (".jpc",".jpp"), "Pass .jpc or .jpp via UCI EvalFile")
    for key in ("dev", "dev_EvalFile"):
        require(re.fullmatch("[a-f0-9]{64}", sha.get(key, "")), f"Missing or invalid {key} hash")
    # The worker records only the executable basename. Relative EvalFile paths
    # are resolved from its directory, just as in run.start_external.
    folders = (ROOT / "engine", OUT, ROOT / "models", ROOT)
    installed = [p / exe for p in folders if (p / exe).is_file()]
    if installed:
        installed = [p for p in installed if digest(p) == sha["dev"]]
        require(installed, f"Candidate executable changed: {exe.name}")
    paths = [p.parent / weights for p in installed] or [p / weights for p in folders]
    require(any(p.is_file() and digest(p) == sha["dev_EvalFile"] for p in paths),
            f"Cannot verify EvalFile against its recorded digest: {weights.name}")
    return dict(engine=exe.name, engine_sha256=sha["dev"], weights=weights.name,
                weights_sha256=sha["dev_EvalFile"], options=options)


def telemetry(trial):
    cfg, result, pairs = trial["config"], trial["results"], trial["pairs"]
    test = result["id"]
    stats = {"dev": Counter(), "base": Counter()}
    files = [RUNS / "replays" / f"{test}-{i}.json" for i in range(1, result["games"] + 1)]
    if not any(p.exists() for p in files):
        return None
    for i, path in enumerate(files):
        replay = json.loads(path.read_bytes())
        require((replay["testId"], replay["gameNumber"]) == (test, i + 1), f"Wrong replay {path}")
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', replay["pgn"], flags=re.M))
        sides = ("dev", "base") if i % 2 == 0 else ("base", "dev")
        pair = pairs[i // 2]
        require([headers["White"], headers["Black"]] == [cfg[s + "_label"] for s in sides]
                and headers["Opening"] == pair["opening"], f"Wrong colors or opening in {path}")
        white = {"1-0": 1, "1/2-1/2": .5, "0-1": 0}[headers["Result"]]
        require(pair["dev_points"][i % 2] == (1 - white if i % 2 else white), f"Wrong result in {path}")
        for ply, frame in enumerate(replay["frames"][:-1]):
            entry = frame["engines"][ply % 2]
            if not entry:  # Opening book.
                continue
            require(entry["ply"] == ply, f"Stale reading in {path}, ply {ply}")
            c = stats[sides[ply % 2]]
            c["moves"] += 1
            for key in ("depth", "nodes", "timeMs"):
                if entry.get(key) is not None:
                    c[key] += entry[key]
                    c[key + "N"] += 1
    out = {}
    for side, c in stats.items():
        require(c["moves"], f"No {side} moves recorded in #{test}")
        def avg(key):
            return round(c[key] / c[key + "N"], 3) if c[key + "N"] else None
        wall = [p.get(side + "_wall_ns") for p in pairs]
        out[side] = dict(moves=c["moves"], mean_depth=avg("depth"), mean_nodes=avg("nodes"),
                         mean_uci_ms=avg("timeMs"), depth_samples=c["depthN"],
                         mean_wall_ms=(round(sum(wall) / 1e6 / c["moves"], 3)
                                       if None not in wall else None))
    return out


def match(test, trial):
    cfg, r, pairs = trial["config"], trial.get("results"), trial["pairs"]
    require(r and r["id"] == test and not r["error"] and
            r["games"] == cfg["games"] == 2 * len(pairs) > 0, f"Incomplete test #{test}")
    require((r["dev"], r["base"]) == (cfg["dev_label"], cfg["base_label"])
            and r["tc"] == cfg["tc"] == cfg["base_tc"], f"Labels or budgets disagree in #{test}")
    require([p["opening"] for p in pairs] == trial["openings"]
            and len(set(trial["openings"])) == len(pairs), f"Bad opening pairs in #{test}")
    scores = [p["dev_points"] for p in pairs]
    require(all(len(s) == 2 and set(s) <= {0, .5, 1} for s in scores), f"Bad points in #{test}")
    counts = Counter(x for pair in scores for x in pair)
    hist = Counter(int(2 * sum(pair)) for pair in scores)
    require([counts[x] for x in (1, .5, 0)] == [r["wins"], r["draws"], r["losses"]]
            and [hist[x] for x in range(5)] == r["penta"], f"Score mismatch in #{test}")
    interval = [round(x, 2) for x in Elo(r["penta"])] if len(hist) > 1 else None
    require(interval == r.get("openbench_elo_lower_point_upper"), f"OpenBench Elo mismatch in #{test}")
    # A sweep has no finite point estimate. Equal pair scores give no variance.
    delta = interval[1] if interval else None
    if not interval and counts[1] != r["games"] and counts[0] != r["games"]:
        points = counts[1] + counts[.5] / 2
        delta = round(400 * math.log10(points / (r["games"] - points)), 2)
    # OpenBench clamps extreme probabilities to 0.001 and 0.999.
    ci = [x if abs(x) < 1199.82 else None for x in interval[::2]] if interval else None
    return dict(id=test, candidate=r["dev"], opponent=r["base"], tc=r["tc"], games=r["games"],
                wins=r["wins"], draws=r["draws"], losses=r["losses"], penta=r["penta"],
                score_pct=round(100 * (counts[1] + counts[.5]/2) / r["games"], 3),
                elo_delta=delta, paired_95=ci, telemetry=telemetry(trial))


def calibration(trials):
    """Use the strength.py fixed-slope fit on whole opening pairs shared across levels."""
    ratings = defaultdict(dict)
    controls = set()
    for t in trials:
        c, h = t["config"], t["sha256"]
        options = dict(c["base_config"])
        level = int(options.pop("UCI_Elo"))
        controls.add((h["base"], h["book"], c["tc"], c["jobs"], c["max_plies"],
                      c["no_adjudication"], json.dumps(options, sort_keys=True)))
        for pair in t["pairs"]:
            key = pair["opening"]
            require(key not in ratings[level], f"Repeated pair at Stockfish {level}: {key}")
            ratings[level][key] = sum(pair["dev_points"])
    require(len(controls) == 1, "Inconsistent Stockfish ladder conditions")
    levels = np.array(sorted(ratings))
    names = sorted({name for column in ratings.values() for name in column})
    data = np.array([[ratings[k].get(n, np.nan) for k in levels] for n in names])
    score = np.nanmean(data, axis=0) / 2
    out = dict(ids=[t["results"]["id"] for t in trials], levels=levels.tolist(),
               opening_pairs=len(names), elo=None, bootstrap_95=None)
    varied = np.flatnonzero(np.nanstd(data, axis=0) > 0)
    if not any(score[i] >= .5 >= score[j] for i in varied for j in varied if i < j):
        return dict(out, note="No calibration. Two variable levels must bracket a 50% score.")
    games, points = np.isfinite(data) * 2, np.nansum(data, axis=1)
    n = len(names)
    weights = np.random.default_rng(SEED).multinomial(n, np.full(n, 1/n), size=REPS)
    estimate = fit(levels, np.array([points.sum()]), games.sum(axis=0, keepdims=True))[0]
    samples = fit(levels, weights @ points, weights @ games)
    ci = np.quantile(samples, [.025, .975], method="nearest")
    out.update(elo=round(float(estimate), 1), resamples=REPS,
               bootstrap_95=[round(float(v), 1) if math.isfinite(v) else None for v in ci])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int)
    parser.add_argument("--prefix", default="frozen")
    args = parser.parse_args()
    require(len(set(args.ids)) == len(args.ids), "Duplicate match ID")
    require(re.fullmatch(r"[\w-]+", args.prefix), "Use a filename prefix without paths")
    records, ladders = [], defaultdict(list)
    identity = None
    for test in args.ids:
        trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
        who = candidate(trial)
        require(identity is None or who == identity, f"Candidate weights, options or binary changed in #{test}")
        identity = who
        row = match(test, trial)
        records.append(row)
        cfg = trial["config"]
        opt = cfg.get("base_config", {})
        if (cfg.get("base_uci", {}).get("name") == "Stockfish 19"
                and opt.get("UCI_LimitStrength") is True and "UCI_Elo" in opt):
            ladders[cfg["tc"]].append(trial)
        print(f"#{test} {row['opponent']} {row['tc']} {row['wins']}-{row['draws']}-{row['losses']} "
              f"score {row['score_pct']}%  Elo delta {row['elo_delta']}  paired 95% {row['paired_95']}")
        for side, stats in (row["telemetry"] or {}).items():
            print(f"  {side}: depth {stats['mean_depth']}, {stats['mean_wall_ms']} wall ms/move")
    calibrated = {tc: calibration(ts) for tc, ts in ladders.items()}
    for tc, info in calibrated.items():
        print(f"Stockfish 19 local scale {tc}: {info}")
    result = dict(candidate=identity, matches=records, calibration=calibrated,
                  note="Scores and deltas are candidate-relative. Stockfish UCI levels set a local scale only.")
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{args.prefix}-matches.json"
    dest.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(dest)


if __name__ == "__main__":
    main()
