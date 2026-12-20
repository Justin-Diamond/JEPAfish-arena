"""Separate predictive training from decision-time forecasting at equal search budgets."""
from pathlib import Path
import argparse
import json
import subprocess
import sys
import time

from championship import ROOT
from expanded import digest

# Same one-million-game encoder for the two JEPA modes.
BASE = ("Supervised evaluator", "million-baseline.nnue", "tuned")
TRAINED = ("Predictive training", "million-jepa.nnue", "tuned")
RELEASE = ("Training plus root forecasts", "JEPAfish-v1.nnue", "foresight")
TESTS = {"training": (TRAINED, BASE), "forecast": (RELEASE, TRAINED), "full": (RELEASE, BASE)}


def run(which, jobs):
    dev, base = TESTS[which]
    target = ROOT / f"runs/isolate-{which}.log"
    args = [sys.executable, "-u", "bench/run.py", "--book", "bench/combined.txt",
            "--games", "400", "--nodes", "8000", "--hash", "16", "--seed", "81",
            "--max-plies", "300", "--no-adjudication", "--no-feed", "--jobs", str(jobs)]
    for slot, (name, net, mode) in (("dev", dev), ("base", base)):
        path = ROOT / "models" / net
        if not path.is_file():
            raise FileNotFoundError(path)
        args += [f"--{slot}-label", name, f"--{slot}-mode", mode, f"--{slot}-model", str(path)]
    if which == "forecast":
        assert (ROOT / "models" / dev[1]).read_bytes() == (ROOT / "models" / base[1]).read_bytes()
    if not target.exists() or not target.read_text(encoding="utf8").strip().endswith("}"):
        with target.open("w", encoding="utf8") as f:
            subprocess.run(args, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, check=True)
        time.sleep(20)
    result = json.loads(target.read_text(encoding="utf8").splitlines()[-1])
    number = result["id"]
    print(result, flush=True)
    assert result["games"] == 400 and not result["error"]
    subprocess.run([sys.executable, "bench/audit.py", str(number)], cwd=ROOT, check=True)
    match = json.loads((ROOT / f"runs/match-{number}.json").read_bytes())
    assert match["results"] == result
    config = match["config"]
    for slot, (name, net, mode) in (("dev", dev), ("base", base)):
        assert config[slot+"_mode"] == mode and config[slot+"_model"] == net
        assert result[slot] == name and match["sha256"][slot] == digest(ROOT / "models" / net)
    assert config["nodes"] == 8000 and config["hash"] == 16 and config["seed"] == 81
    assert config["no_adjudication"] and config["max_plies"] == 300
    assert match["sha256"]["book"] == digest(ROOT / "bench/combined.txt")
    info = dict(results=result, sha256=match["sha256"], openings=match["openings"],
                pairs=[r["dev_points"] for r in match["pairs"]])
    (ROOT / f"bench/isolate_{which}.json").write_text(
        json.dumps(info, separators=(",", ":"))+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("which", choices=list(TESTS))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    run(args.which, args.jobs)
