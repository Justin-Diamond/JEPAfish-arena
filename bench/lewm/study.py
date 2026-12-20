"""Run one additional OpenBench match or audit both matches and export their PGNs."""
from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RIVAL = ROOT / ".rivals" / "lewm-chess"
RUNS = ROOT / "runs"
PLAYERS = {"JEPAfish": ("JEPAfish-v1.nnue", "foresight"),
           "Benchmark NNUE": ("million-baseline.nnue", "tuned")}
OPPONENT = "LeWM-Chess"


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify_source():
    for name in ("adapter.py", "check.py", "launcher.c"):
        check(digest(RIVAL / name) == digest(HERE / name), f"Stale local {name}")
    return {name: digest(RIVAL / name) for name in (
        "adapter.py", "check.py", "launcher.c", "train.py", "app.py", "lewm_chess_latest.pt")}


def play(player):
    verify_source()
    model, mode = PLAYERS[player]
    subprocess.run([
        sys.executable, "-u", "bench/run.py", "--dev-label", player + " (supplement)",
        "--dev-model", "models/" + model, "--dev-mode", mode,
        "--base-label", OPPONENT, "--base-engine", ".rivals/lewm-chess/lewm.exe",
        "--book", "bench/final50.txt", "--games", "100", "--seed", "701", "--hash", "16",
        "--jobs", "1", "--movetime", "20", "--max-plies", "300", "--no-adjudication", "--no-feed",
    ], cwd=ROOT, check=True)


def telemetry(side, reports, pairs):
    times = sorted(e["timeMs"] for e in reports)
    nodes = sum(e["nodes"] for e in reports)
    wall = sum(p[side + "_wall_ns"] for p in pairs) / 1e6
    check(sum(times) == sum(p[side + "_uci_ms"] for p in pairs), "Mismatched reported times")
    check(nodes == sum(p[side + "_nodes"] for p in pairs), "Mismatched reported nodes")
    result = {
        "moves": len(times),
        "meanWallMs": round(wall / len(times), 3),
        "meanUciMs": round(statistics.mean(times), 3),
        "medianUciMs": statistics.median(times),
        "p95UciMs": times[math.ceil(len(times) * .95) - 1],
        "over20UciMs": sum(t > 20 for t in times),
    }
    if side == "dev":
        result["meanDepth"] = round(statistics.mean(e["depth"] for e in reports), 3)
        result["nodes"] = nodes
        result["wallNps"] = round(1000 * nodes / wall)
        horizons = Counter(e["horizon"] for e in reports if "horizon" in e)
        if horizons:
            result["horizonCounts"] = dict(sorted(horizons.items()))
    else:
        check(all(e["nodes"] == 1 for e in reports), "Expected one policy call per move")
        result["policyCalls"] = nodes
    return result


def extract(player, test):
    trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
    cfg, hashes, result = trial["config"], trial["sha256"], trial["results"]
    model, mode = PLAYERS[player]
    expected = {"dev_label": player + " (supplement)", "base_label": OPPONENT,
                "dev_model": model, "dev_mode": mode, "base_engine": "lewm.exe",
                "base_mode": "external", "base_option": [], "book": "final50.txt",
                "seed": 701, "games": 100, "jobs": 1, "hash": 16, "max_plies": 300,
                "no_adjudication": True, "movetime": 20, "tc": "MT=20", "base_tc": "MT=20"}
    check(all(cfg[k] == v for k, v in expected.items()), "Study settings changed")
    check(result["id"] == test and len(trial["pairs"]) == 50, "Wrong test or opening count")
    paths = {"engine": ROOT / "engine/jepa.exe", "dev": ROOT / "models" / model,
             "base": RIVAL / "lewm.exe", "book": ROOT / "bench" / cfg["book"]}
    if mode == "foresight":
        paths["dev_pred"] = ROOT / "models" / (model + ".pred")
    check(hashes == {key: digest(f) for key, f in paths.items()}, "Model or executable changed")
    for attempt in range(8):
        audit_process = subprocess.run([sys.executable, "bench/audit.py", str(test)], cwd=ROOT,
                                       capture_output=True, text=True)
        if audit_process.returncode == 0:
            break
        if "Still processing individual PGNs" not in audit_process.stderr or attempt == 7:
            raise RuntimeError(audit_process.stderr)
        time.sleep(5)
    audit = audit_process.stdout
    print(audit.strip(), flush=True)
    pgns, entries = [], {"dev": [], "base": []}
    for i in range(1, 101):
        data = json.loads((RUNS / "replays" / f"{test}-{i}.json").read_bytes())
        check(data["testId"] == test and data["gameNumber"] == i, "Wrong replay")
        pgns.append(data["pgn"].strip())
        for ply, frame in enumerate(data["frames"][:-1]):
            report = frame["engines"][ply % 2]
            if not report:
                continue
            side = "dev" if (i + ply) % 2 else "base"
            check(report["mode"] == cfg[side + "_mode"] and report["ply"] == ply, "Mismatched report")
            entries[side].append(report)
    path = HERE / (player.replace(" ", "-") + "-vs-LeWM.pgn")
    payload = ("\n\n".join(pgns) + "\n").encode("utf8")
    check(payload.count(b'[Event "') == 100, "Missing games")
    path.write_bytes(payload)
    # The difference in Elo has no finite maximum-likelihood estimate after a sweep.
    summary = {k: v for k, v in result.items() if k != "openbench_elo_lower_point_upper"}
    summary.update(score=(result["wins"] + .5 * result["draws"]) / result["games"],
                   audit=audit.strip(), pgn=path.name, pgnSha256=digest(path),
                   sha256=hashes, config=cfg,
                   telemetry={k: telemetry(k, v, trial["pairs"]) for k, v in entries.items()},
                   openingPoints=[dict(opening=p["opening"], points=p["dev_points"]) for p in trial["pairs"]])
    return summary


def export(fish, benchmark):
    data = {"opponent": OPPONENT, "opponentFiles": verify_source(),
            "matches": [extract(player, n) for player, n in zip(PLAYERS, (fish, benchmark))]}
    a, b = data["matches"]
    check([p["opening"] for p in a["openingPoints"]] == [p["opening"] for p in b["openingPoints"]],
          "Different opening order")
    (HERE / "result.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n",
                                      encoding="utf8", newline="\n")
    for m in data["matches"]:
        print(m["dev"], m["telemetry"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--play", choices=list(PLAYERS))
    action.add_argument("--export", metavar=("JEPAFISH_ID", "BENCHMARK_ID"), type=int, nargs=2)
    args = parser.parse_args()
    play(args.play) if args.play else export(*args.export)
