"""Run same-search, fixed-node comparisons before testing the million-game models in the field."""

import json
from pathlib import Path
import subprocess
import sys
import time
import argparse

from championship import ROOT


def run(family, jobs, wait):
    prefix = "JEPA" if family == "jepa" else "Benchmark NNUE"
    model = ROOT / "models" / f"million-{family}"
    deadline = time.monotonic() + 4 * 3600
    while wait and not model.with_suffix(".json").exists() and time.monotonic() < deadline:
        time.sleep(10)
    info = json.loads(model.with_suffix(".json").read_bytes())
    assert info["shards"] == 2004 and info["epochs"] == 10 and info["kind"] == family
    logfile = ROOT / f"runs/million-control-{family}.log"
    if not logfile.exists() or not logfile.read_text(encoding="utf8").strip().endswith("}"):
        command = [sys.executable, "-u", "bench/run.py", "--dev-mode", "heuristic",
                   "--base-mode", "heuristic", "--book", "bench/combined.txt",
                   "--games", "400", "--nodes", "8000", "--seed", "81",
                   "--hash", "16", "--jobs", str(jobs), "--max-plies", "300",
                   "--no-feed", "--no-adjudication", "--dev-model", str(model.with_suffix(".nnue")),
                   "--dev-label", prefix + " 1M games", "--base-model", f"models/large-{family}.nnue",
                   "--base-label", prefix + " 298k games"]
        with logfile.open("w", encoding="utf8") as out:
            subprocess.run(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, check=True)
    record = json.loads(logfile.read_text(encoding="utf8").splitlines()[-1])
    assert record["games"] == 400 and not record["error"]
    print(record, flush=True)
    return record["id"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    ids = [run(family, args.jobs, args.wait) for family in ("baseline", "jepa")]
    time.sleep(18)
    subprocess.run([sys.executable, "-u", "bench/audit.py", *map(str, ids)], cwd=ROOT, check=True)
    (ROOT / "runs/million-controls.verified").write_text(json.dumps(ids), encoding="utf8")
