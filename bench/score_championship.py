"""Verify completed championship matches and judge moves as tests finish."""

import argparse
import json
import subprocess
import sys
import time
from championship import CANDIDATE, FIELD, LOCAL, LADDER, ROOT, BOOK

RUNS = ROOT / "runs"
out = RUNS / "final-judge"


def completed():
    for path in sorted(RUNS.glob("match-*.json"), key=lambda p: int(p.stem.split("-")[1])):
        match = json.loads(path.read_bytes())
        cfg, r = match["config"], match.get("results")
        if (
            cfg["dev_label"] == CANDIDATE
            and cfg["book"] == BOOK
            and r
            and not r["error"]
            and cfg["games"] == r["games"]
        ):
            yield r["id"], r["base"]


def run(watch, jobs):
    out.mkdir(exist_ok=True)
    errors = set()
    while True:
        pool = dict(completed())
        results = out / "summary.json"
        scored = json.loads(results.read_bytes()) if results.exists() else {}
        todo = [k for k in pool if str(k) not in scored and k not in errors]
        if todo:
            k = todo[0]
            p = subprocess.run(
                [
                    sys.executable,
                    "-u",
                    "bench/acpl.py",
                    str(k),
                    "--jobs",
                    str(jobs),
                    "--nodes",
                    "12000",
                    "--out",
                    str(out),
                ],
                cwd=ROOT,
            )
            if p.returncode:
                errors.add(k)
            continue
        missing = [k for k in pool if k not in errors and not (out / f"{k}.verified").exists()]
        if missing:
            for k in missing:
                p = subprocess.run(
                    [sys.executable, "-u", "bench/audit.py", str(k)],
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                print(p.stdout[-420:], flush=True)
                if not p.returncode:
                    (out / f"{k}.verified").write_text(p.stdout, encoding="utf8")
                else:
                    errors.add(k)
            if not errors:
                continue
        if (
            not watch
            or len(pool) >= len(LOCAL) + len(LADDER) + len(FIELD)
            or (out / "finish").exists()
        ):
            break
        time.sleep(7)
    if errors:
        print("Check logs for", errors)
    print("Scores", len(pool), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    run(args.watch, args.jobs)
