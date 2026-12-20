"""Isolate the static rule-based term in the million-game JEPAfish configuration.

Make an experiment-only copy of the C++ engine in runs/. Both players use that
single binary, identical weights, horizons and 8k-node search. A named directory
switches off the positional term for the neural-only arm. Emit a separate
diagnostic in that case and independently validate every arm's static scores.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from influence import positions
from speed import ROOT, digest, start, search

SRC = ROOT / "engine"
WORK = ROOT / "runs" / "ablate-blend"
NET = ROOT / "models" / "JEPAfish-v1.nnue"
EXE = WORK / "blend.exe"
CONTROL = WORK / "neural-only" / NET.name
BOOK = ROOT / "bench" / "combined.txt"
LABELS = ["Static blend", "Neural value only"]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def stage():
    CONTROL.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", ".pred"):
        shutil.copyfile(str(NET) + suffix, str(CONTROL) + suffix)
    for name in ("main.cpp", "project.hpp", "search.hpp", "nnue.hpp"):
        s = (SRC / name).read_text(encoding="utf8")
        if name == "nnue.hpp":
            token = "inline void loadNetwork(const string& path) {"
            check(s.count(token) == 1, "network loader changed")
            s = s.replace(token, "inline bool useBlend = true;\n" + token +
                          '\n    useBlend=filesystem::path(path).parent_path().filename()!="neural-only";')
        if name == "search.hpp":
            token = "if (mode==HEURISTIC || tuned())"
            key = r'out<<",\"blendCp\":["'
            check(s.count(token) == 1 and s.count(key) == 1, "search code changed")
            s = s.replace(token, "if (useBlend && (mode==HEURISTIC || tuned()))")
            s = s.replace(key, r'out<<(useBlend?",\"blendCp\":[":",\"neuralOnlyCp\":[")')
        (WORK / name).write_text(s, encoding="utf8", newline="\n")
    subprocess.run([str(SRC / ".compiler/ziglang/zig.exe"), "c++", "-std=c++17", "-O3",
                    "-DNDEBUG", "-march=haswell", "-ffp-contract=fast", "-fno-math-errno",
                    "-fno-trapping-math", "-I", str(SRC), "main.cpp", "-o", EXE.name],
                   cwd=WORK, check=True)
    print("Built", digest(EXE), flush=True)


def parity():
    rows = []
    with ExitStack() as stack:
        procs = [start(stack, exe, model, "foresight", 16)
                 for exe, model in ((SRC/"jepa.exe", NET), (EXE, NET), (EXE, CONTROL))]
        for name, board in positions():
            a, b, c = [search(p, board, 8000, "foresight") for p in procs]
            for v in (a,b,c):
                v.pop("wall_ns")
            check(a == b, f"Failed reference parity at {name}")
            rows.append(dict(opening=name, withBlend=b, withoutBlend=c))
    check(len(rows) == 300 and any(r["withBlend"] != r["withoutBlend"] for r in rows), "parity")
    print("All 300 searches agree with the unmodified research binary", flush=True)
    return rows


def verify(test, rows):
    subprocess.run([sys.executable, "bench/audit.py", str(test)], cwd=ROOT, check=True)
    data = json.loads((ROOT / "runs" / f"match-{test}.json").read_bytes())
    results, cfg, sha = data["results"], data["config"], data["sha256"]
    check(results["games"] == 400 and not results["error"] and results["tc"] == "N=8000", "test")
    check([results["dev"], results["base"]] == LABELS, "players")
    check(sha["engine"] == digest(EXE) and sha["dev"] == sha["base"] == digest(NET)
          and sha["dev_pred"] == sha["base_pred"] == digest(Path(str(NET)+".pred"))
          and sha["book"] == digest(BOOK), "engine files")
    check(cfg["nodes"] == 8000 and cfg["hash"] == 16 and cfg["seed"] == 81
          and cfg["dev_mode"] == cfg["base_mode"] == "foresight" and cfg["max_plies"] == 300
          and cfg["no_adjudication"], "protocol")
    check(data["openings"] == json.loads((ROOT / "bench/isolate_forecast.json").read_bytes())["openings"],
          "different openings")
    counts = [0, 0]
    for game in range(1, 401):
        r = json.loads((ROOT / "runs/replays" / f"{test}-{game}.json").read_bytes())
        for ply, frame in enumerate(r["frames"][:-1]):
            record = frame["engines"][ply%2]
            if not record:
                continue
            side = (game + ply + 1) % 2
            key = ("blendCp", "neuralOnlyCp")[side]
            neural, rule, score = record[key]
            check(record["mode"] == "foresight" and record["ply"] == ply
                  and score == (neural if side else int((neural + rule)/2)), "score")
            counts[side] += 1
    check(min(counts) > 0, "telemetry")
    report = dict(results=results, sha256=sha, reference=digest(SRC/"jepa.exe"),
                  openings=data["openings"], pairs=[r["dev_points"] for r in data["pairs"]],
                  verifiedStaticScores=counts, referenceParity=len(rows), trials=rows)
    (ROOT / "bench/isolate_blend.json").write_text(
        json.dumps(report, separators=(",", ":"))+"\n", encoding="utf8")
    print(results, counts, flush=True)


def run(jobs, existing):
    if not existing:
        stage()
    rows = parity()
    if existing:
        return verify(existing, rows)
    log = WORK / "match.log"
    check(not log.exists(), "Use --verify with the existing OpenBench test ID")
    args = [sys.executable, "-u", "bench/run.py", "--book", str(BOOK), "--engine", str(EXE),
            "--games", "400", "--nodes", "8000", "--hash", "16", "--seed", "81",
            "--max-plies", "300", "--no-adjudication", "--no-feed", "--jobs", str(jobs)]
    for side, name, net in zip(("dev","base"), LABELS, (NET,CONTROL)):
        args.extend([f"--{side}-label", name, f"--{side}-mode", "foresight", f"--{side}-model", str(net)])
    with log.open("x", encoding="utf8") as f:
        subprocess.run(args, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, check=True)
    results = json.loads(log.read_text(encoding="utf8").splitlines()[-1])
    print(results, flush=True)
    time.sleep(20)
    verify(results["id"], rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--verify", type=int, metavar="TEST_ID")
    args = parser.parse_args()
    run(args.jobs, args.verify)
