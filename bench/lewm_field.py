"""Schedule the pinned LeWM-Chess v2 policy against its assigned Arena opponents.

Run bench/lewm_field.py --jobs 4 for 21 matches alongside two archived matches.
The job count is an upper bound subject to CPU and Windows commit headroom. Use --status
to check completed legs. PGN audits and ACPL use the independent field watcher.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from four_arena import (ROOT, BIG, CLASSIC, CONTROL, ENGINE, GPU, LARGE, NETS,
                        OLD, PLAYERS, digest, read_manifest, ready)
from super_field import SUPER, SUPER_ENGINE, MODEL, base_flags, memory_available
from lewm.study import verify_source

LEWM = "LeWM-Chess"
ADAPTER = ".rivals/lewm-chess/lewm.exe"
OUT = ROOT / "runs/lewm-field"
PRIOR = {307: "JEPAfish (supplement)", 308: "Benchmark NNUE (supplement)"}
SCHEDULE = [BIG, SUPER, *[name for name in PLAYERS if name not in (BIG, LARGE)]]
SCHEDULE += [name for name in OLD if name not in (CLASSIC, CONTROL, GPU)] + [GPU]
assert len(SCHEDULE) == 21 and set(SCHEDULE) == (set(OLD) | set(PLAYERS) | {SUPER}) - {CLASSIC, CONTROL, LARGE}
TOTAL = len(PRIOR) + len(SCHEDULE)


def flags(opponent):
    if opponent == SUPER:
        return ["--engine", SUPER_ENGINE, "--base-model", MODEL, "--base-mode", "super"]
    if opponent == BIG:
        return ["--engine", ENGINE, "--base-model", NETS[BIG], "--base-mode", "tuned"]
    return base_flags(opponent)


def logname(opponent):
    # Keep existing archive slots stable. The withdrawn Large matchup occupied slot 20.
    index = 21 if opponent == GPU else SCHEDULE.index(opponent)
    return OUT / f"leg-{index:02}.log"


def validate(opponent):
    if opponent in PRIOR:
        trial = read_manifest(ROOT / f"runs/match-{opponent}.json")
        result = trial["results"]
        assert result["id"] == opponent
        labels = (PRIOR[opponent], LEWM)
        side = "base"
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
        labels = (LEWM, opponent)
        side = "dev"
    c, h = trial["config"], trial["sha256"]
    assert (c["dev_label"], c["base_label"]) == (result["dev"], result["base"]) == labels
    assert result["games"] == c["games"] == 100 and not result["error"]
    assert result["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    assert h[side] == digest(ADAPTER) and c[side + "_mode"] == "external"
    assert c[side + "_option"] == [] and c[side + "_uci"]["name"] == "LeWM-Chess v2"
    if opponent in PRIOR:
        saved = read_manifest(ROOT / "bench/lewm/result.json")["matches"][opponent - 307]
        assert saved["id"] == result["id"] and saved["sha256"] == h
        assert h["engine"] == digest("engine/jepa.exe")
        if opponent == 307:
            assert h["dev"] == digest("models/JEPAfish-v1.nnue") and c["dev_mode"] == "foresight"
            assert h["dev_pred"] == digest("models/JEPAfish-v1.nnue.pred")
        else:
            assert h["dev"] == digest("models/million-baseline.nnue") and c["dev_mode"] == "tuned"
    elif opponent in (SUPER, BIG):
        args = flags(opponent)
        assert h["engine"] == digest(args[1]) and h["base"] == digest(args[3])
        assert c["base_mode"] == args[5]
        if opponent == SUPER:
            assert h["base_pred"] == digest(MODEL + ".pred")
        else:
            assert "base_pred" not in h
    else:
        args = flags(opponent)
        assert c["base_mode"] == "external" and c["base_option"] == args[3::2]
        assert h["base"] == digest(args[1])
        if opponent in NETS:
            assert h["base_Model"] == digest(NETS[opponent])
    return trial


def completed():
    """Yield all validated manifests, preserving raw orientation and both supplement labels."""
    reference = validate(307)
    yield reference
    for opponent in (308, *SCHEDULE):
        trial = validate(opponent)
        if trial:
            assert trial["openings"] == reference["openings"]
            yield trial


def headroom():
    """Free physical memory, system commit allowance and spare logical CPUs."""
    if os.name != "nt":
        return memory_available(), memory_available(), max(0, (os.cpu_count() or 1) - os.getloadavg()[0])
    def times():
        idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            raise ctypes.WinError()
        return idle.value, kernel.value + user.value
    idle, total = times()
    time.sleep(2)
    idle2, total2 = times()
    spare = (idle2 - idle) / max(1, total2 - total) * (os.cpu_count() or 1)
    status = (ctypes.c_uint64 * 8)()
    status[0] = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    return status[2] / 2**30, status[4] / 2**30, spare


def capacity(opponent, limit):
    # Every worker starts a separate single-threaded CPU PyTorch runtime.
    # Leave room for model loading, the other Arena workers and the trainer.
    if opponent == GPU:
        limit = 1
    elif opponent == "Smallbrain 7":
        limit = min(limit, 4)
    while True:
        ram, commit, spare = headroom()
        jobs = min(limit, int((ram - 2) / 1.4), int((commit - 1.5) / 2.2), int(spare))
        print(time.ctime(), opponent, f"{ram:.1f} GiB RAM, {commit:.1f} GiB commit, {spare:.1f} CPUs available",
              f"using {jobs} jobs" if jobs > 0 else "waiting", flush=True)
        if jobs > 0:
            return jobs
        time.sleep(12)


def archive_startup_failure(path):
    """Keep diagnostic logs if the initial UCI handshake timed out before LocalTest."""
    if not path.exists():
        return False
    data = path.read_text(encoding="utf8")
    if ("engines, hashes = start_players(args, cleanup)" not in data
            or "OpenBench http" in data or not data.rstrip().endswith("TimeoutError")):
        return False
    # The roster builder starts LocalTest only after both engines are ready.
    # Never retry a started match or replace an in-progress log.
    path.rename(path.with_suffix(f".startup-{time.time_ns()}.log"))
    return True


def launch(opponent, limit):
    if validate(opponent):
        return
    if opponent in NETS:
        assert ready(opponent)
    path = logname(opponent)
    archive_startup_failure(path)
    for attempt in range(3):
        jobs = capacity(opponent, limit)
        cmd = [sys.executable, "-B", "-u", "bench/lewm_field.py", "--dev-engine", ADAPTER,
               "--dev-label", LEWM, "--base-label", opponent, *flags(opponent),
               "--book", "bench/final50.txt", "--seed", "701", "--games", "100",
               "--movetime", "20", "--hash", "16", "--jobs", str(jobs),
               "--no-feed", "--no-adjudication", "--max-plies", "300"]
        with path.open("x", encoding="utf8") as log:
            status = subprocess.call(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                env=dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
                         OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1", JEPAFISH_LEWM_WORKER="1"))
        if not status:
            print(validate(opponent)["results"], flush=True)
            return
        if attempt == 2 or not archive_startup_failure(path):
            raise RuntimeError(path.read_text(encoding="utf8").splitlines()[-12:])
        time.sleep(30)


if os.environ.get("JEPAFISH_LEWM_WORKER") == "1":
    # Isolated run.py worker and its Windows spawn children. Loading PyTorch and
    # the 204 MB model can exceed 30 seconds under contention. Extend only the
    # LeWM initialization timeout, then restore the ordinary UCI response limit.
    import chess.engine
    import run
    ordinary_uci = chess.engine.SimpleEngine.popen_uci

    def start_uci(command, *, timeout=10, **kwargs):
        if Path(command).name != "lewm.exe":
            return ordinary_uci(command, timeout=timeout, **kwargs)
        engine = ordinary_uci(command, timeout=180, **kwargs)
        engine.timeout = timeout
        return engine

    chess.engine.SimpleEngine.popen_uci = staticmethod(start_uci)
    if __name__ == "__main__":
        args = run.options()
        if args.dev_label == LEWM and args.base_label == LARGE:
            raise SystemExit("JEPAfish Large was removed from this schedule.")
        run.run(args)
        sys.exit(0)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 7), default=4)
    parser.add_argument("--status", action="store_true")
    opts = parser.parse_args()
    print("Complete", len(list(completed())), "of", TOTAL, flush=True)
    if not opts.status:
        assert verify_source() == read_manifest(ROOT / "bench/lewm/result.json")["opponentFiles"]
        OUT.mkdir(parents=True, exist_ok=True)
        for opponent in SCHEDULE:
            launch(opponent, opts.jobs)
        assert len(list(completed())) == TOTAL
        print("All", TOTAL, "LeWM field legs complete", flush=True)
