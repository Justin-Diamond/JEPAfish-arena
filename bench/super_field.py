"""Complete the Super JEPAfish field once. A valid leg is never replayed.

Run bench/super_field.py --jobs 10 or use --status to verify completed legs.
The original trial 552 retains its literal JEPAfish base label. Subsequent
trials use the existing field's labels. PGN audits run independently.
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import time

from four_arena import (ROOT, BIG, CLASSIC, CONTROL, ENGINE, GPU, LARGE, NETS,
                        OLD, PLAYERS, digest, flags, read_manifest, ready)

SUPER = "Super JEPAfish"
SUPER_ENGINE = "engine/super384.exe"
MODEL = "models/super384/live.nnue"
BENCHMARK = "Benchmark NNUE 384 (1M)"
OUT = ROOT / "runs/super-field"
SCHEDULE = ["Blind JEPAfish", BENCHMARK, "Blind Benchmark NNUE"]
SCHEDULE += [opponent for opponent in OLD if opponent != GPU] + [LARGE, GPU]
assert len(SCHEDULE) == 22 and set(SCHEDULE) == (set(OLD) | set(PLAYERS)) - {BIG}


def base_flags(opponent):
    if opponent == BENCHMARK:
        return ["--base-engine", ENGINE, "--base-option", "Model=../" + NETS[opponent],
                "--base-option", "Mode=tuned"]
    return flags("base", opponent)


def logname(opponent):
    return OUT / f"leg-{SCHEDULE.index(opponent):02}.log"


def validate(opponent):
    if opponent == BIG:
        trial = read_manifest(ROOT / "runs/match-552.json")
        result = trial["results"]
        assert result["id"] == 552
    else:
        path = logname(opponent)
        if not path.exists():
            return None
        lines = path.read_text(encoding="utf8").splitlines()
        if not lines or not lines[-1].startswith("{") or not lines[-1].endswith("}"):
            return None
        result = json.loads(lines[-1])
        trial = read_manifest(ROOT / f"runs/match-{result['id']}.json")
        assert result == trial["results"]
    c, h = trial["config"], trial["sha256"]
    assert c["dev_label"] == result["dev"] == SUPER
    assert c["base_label"] == result["base"] == ("JEPAfish" if opponent == BIG else opponent)
    assert c["games"] == result["games"] == 100 and not result["error"]
    assert result["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    assert c["dev_mode"] == "super" and h["engine"] == digest(SUPER_ENGINE)
    assert h["dev"] == digest(MODEL) and h["dev_pred"] == digest(MODEL + ".pred")
    if opponent == BIG:
        assert c["base_mode"] == "tuned" and h["base"] == digest(NETS[BIG]) == h["dev"]
        assert h["base_pred"] == h["dev_pred"]
    else:
        args = base_flags(opponent)
        assert c["base_mode"] == "external" and c["base_option"] == args[3::2]
        assert h["base"] == digest(args[1])
        if opponent in NETS:
            assert h["base_Model"] == digest(NETS[opponent])
        if opponent == CLASSIC:
            assert h["base_Model"] == digest("models/JEPAfish-v1.nnue")
            assert h["base_Model_pred"] == digest("models/JEPAfish-v1.nnue.pred")
        if opponent == CONTROL:
            assert h["base_Model"] == digest("models/million-baseline.nnue")
    return trial


def completed():
    """Yield the original validated manifests, including the reused 552."""
    reference = validate(BIG)
    yield reference
    for opponent in SCHEDULE:
        trial = validate(opponent)
        if trial:
            assert trial["openings"] == reference["openings"]
            yield trial


def memory_available():
    """Physical RAM available to the local CPU workers in GiB."""
    if os.name == "nt":
        status = (ctypes.c_uint64 * 8)()
        status[0] = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise ctypes.WinError()
        return status[2] / 2**30
    return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30


def launch(opponent, jobs):
    if validate(opponent):
        return
    if opponent in (LARGE, GPU):
        while not ready(LARGE):
            time.sleep(10)
    if opponent in NETS:
        assert ready(opponent)
    if opponent == "Smallbrain 7":
        jobs = min(jobs, 6)
    if opponent == GPU:
        jobs = 1
        assert all(validate(name) for name in SCHEDULE if name != GPU)
    while memory_available() < 3:
        print("Waiting for free memory", opponent, flush=True)
        time.sleep(15)
    print("Playing", opponent, jobs, "jobs", round(memory_available(), 2), "GiB free", flush=True)
    cmd = [sys.executable, "-B", "-u", "bench/run.py", "--engine", SUPER_ENGINE,
           "--dev-label", SUPER, "--dev-model", MODEL, "--dev-mode", "super",
           "--base-label", opponent, *base_flags(opponent),
           "--book", "bench/final50.txt", "--seed", "701", "--games", "100",
           "--movetime", "20", "--hash", "16", "--jobs", str(jobs),
           "--no-feed", "--no-adjudication", "--max-plies", "300"]
    path = logname(opponent)
    with path.open("x", encoding="utf8") as log:
        status = subprocess.call(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            env=dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
                     OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1"))
    if status:
        raise RuntimeError(path.read_text(encoding="utf8").splitlines()[-8:])
    print(validate(opponent)["results"], flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=(10, 12), default=10)
    parser.add_argument("--status", action="store_true")
    opts = parser.parse_args()
    print("Complete", len(list(completed())), "of 23", flush=True)
    if not opts.status:
        OUT.mkdir(parents=True, exist_ok=True)
        for opponent in SCHEDULE:
            launch(opponent, opts.jobs)
        assert len(list(completed())) == 23
        print("All 23 field legs complete", flush=True)
