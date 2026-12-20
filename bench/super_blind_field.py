"""Super Blind JEPAfish external field, retaining the two retired Classic records.

Run --jobs 8 for the unplayed legs or --status to validate existing results.
The separate field watcher handles auditing, judging and replay publication.
"""
import argparse
import json
import os
import subprocess
import sys
import time

from four_arena import (ROOT, BIG, CLASSIC, CONTROL, ENGINE, GPU, LARGE, NETS,
                        OLD, PLAYERS, digest, read_manifest, ready)
from lewm_field import (ADAPTER, LEWM, archive_startup_failure as uci_startup_failure, capacity as lewm_capacity,
                        headroom, verify_source)
from super_field import SUPER, SUPER_ENGINE, MODEL as SUPER_MODEL, base_flags

SUPER_BLIND = DEV = "Super Blind JEPAfish"
MODEL = "models/super-blind384/live.nnue"
OUT = ROOT / "runs/super-blind-field"
BLIND = "Blind JEPAfish"
PRIOR = {BLIND: 669, SUPER: 672}
LEGS = [name for name in PLAYERS if name not in (BLIND, LARGE)]
# Keep the original log indices, even for the unplayed Large leg.
LEGS += [name for name in OLD if name != GPU] + [LARGE, GPU, LEWM]
RETIRED = {CLASSIC, CONTROL, LARGE}
SCHEDULE = [name for name in LEGS if name not in RETIRED]
assert len(SCHEDULE) == 20 and set(SCHEDULE).isdisjoint(PRIOR)
assert set(SCHEDULE) | set(PRIOR) == (set(PLAYERS) | set(OLD) | {LEWM, SUPER}) - RETIRED - {LARGE}


def archive_startup_failure(path):
    """Only retry a known pre-test failure. Preserve the trace for review."""
    if uci_startup_failure(path):
        return True
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf8")
    # profile.save is inside transaction.atomic, before Test.objects.create.
    # A failed SQLite lock upgrade here has not assigned a test ID or run a game.
    if ("OpenBench http" in text or "server = LocalTest(args)" not in text
            or "profile.save()" not in text or "openbench_local.py" not in text
            or not text.rstrip().endswith("django.db.utils.OperationalError: database is locked")):
        return False
    path.rename(path.with_suffix(f".startup-{time.time_ns()}.log"))
    return True


def flags(opponent):
    if opponent == BIG:
        return ["--base-engine", ENGINE, "--base-option", "Model=../" + NETS[BIG],
                "--base-option", "Mode=tuned"]
    if opponent == LEWM:
        return ["--base-engine", ADAPTER]
    return base_flags(opponent)


def logname(opponent):
    return OUT / f"leg-{LEGS.index(opponent):02}.log"


def validate(opponent):
    """Return an original OpenBench manifest, or None until it is complete."""
    if opponent in PRIOR:
        test = PRIOR[opponent]
        case = "super-blind-" + ("blind" if opponent == BLIND else "super") + "-time"
        path = ROOT / "runs/super384" / case
        assert path.with_suffix(".verified").read_bytes().startswith(
            f"#{test} verified 100 legal games, 50 paired starts".encode())
        result = read_manifest(path.with_suffix(".json"))
        assert result["id"] == test
    else:
        path = logname(opponent)
        if not path.exists():
            return None
        lines = path.read_text(encoding="utf8").splitlines()
        if not lines or not lines[-1].startswith("{") or not lines[-1].endswith("}"):
            return None
        result = json.loads(lines[-1])
        test = result["id"]
    trial = read_manifest(ROOT / f"runs/match-{test}.json")
    r, c, h = trial["results"], trial["config"], trial["sha256"]
    assert all(result[key] == value for key, value in r.items())
    assert (c["dev_label"], c["base_label"]) == (r["dev"], r["base"]) == (DEV, opponent)
    assert c["games"] == r["games"] == 100 and not r["error"]
    assert r["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    assert c["dev_mode"] == "super" and h["engine"] == digest(SUPER_ENGINE)
    assert h["dev"] == digest(MODEL) == digest(NETS[BLIND])
    assert h["dev_pred"] == digest(MODEL + ".pred") == digest(NETS[BLIND][:-5] + ".predictor")
    if opponent == BLIND:
        assert c["base_mode"] == "tuned" and h["base"] == h["dev"] and "base_pred" not in h
    elif opponent == SUPER:
        assert c["base_mode"] == "super" and h["base"] == digest(SUPER_MODEL)
        assert h["base_pred"] == digest(SUPER_MODEL + ".pred")
    else:
        args = flags(opponent)
        assert c["base_mode"] == "external" and c["base_option"] == args[3::2]
        assert h["base"] == digest(args[1])
        if opponent in NETS:
            assert h["base_Model"] == digest(NETS[opponent])
        if opponent == CLASSIC:
            assert h["base_Model"] == digest("models/JEPAfish-v1.nnue")
            assert h["base_Model_pred"] == digest("models/JEPAfish-v1.nnue.pred")
        if opponent == CONTROL:
            assert h["base_Model"] == digest("models/million-baseline.nnue")
        if opponent == LEWM:
            assert c["base_uci"]["name"] == "LeWM-Chess v2"
    return trial


def completed():
    """Yield verified matches including reused #669 and #672, exactly once."""
    reference = read_manifest(ROOT / "runs/match-552.json")["openings"]
    seen = set()
    for opponent in (*PRIOR, *LEGS):
        trial = validate(opponent)
        if trial:
            assert trial["openings"] == reference
            test = trial["results"]["id"]
            assert test not in seen
            seen.add(test)
            yield trial


def capacity(opponent, limit):
    if opponent == LEWM:
        return lewm_capacity(opponent, min(limit, 4))
    if opponent == GPU:
        limit = 1
    if opponent == "Smallbrain 7":
        limit = min(limit, 5)
    cost = 2.3 if opponent == GPU else .35 if opponent in OLD else .16
    while True:
        ram, commit, spare = headroom()
        jobs = min(limit, int((ram-2)/cost), int((commit-1.6)/cost), int(spare))
        print(time.ctime(), opponent, f"{ram:.1f} GiB free, {commit:.1f} GiB commit, {spare:.1f} CPUs",
              f"using {jobs} jobs" if jobs > 0 else "waiting", flush=True)
        if jobs > 0:
            return jobs
        time.sleep(10)


def launch(opponent, limit):
    if validate(opponent):
        return
    assert opponent in SCHEDULE
    if opponent in NETS:
        assert ready(opponent)
    worker = "bench/run.py"
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONUTF8="1")
    if opponent == LEWM:
        assert verify_source() == read_manifest(ROOT / "bench/lewm/result.json")["opponentFiles"]
        worker = "bench/lewm_field.py"
        env["JEPAFISH_LEWM_WORKER"] = "1"
    path = logname(opponent)
    archive_startup_failure(path)
    for attempt in range(3):
        jobs = capacity(opponent, limit)
        cmd = [sys.executable, "-B", "-u", worker, "--engine", SUPER_ENGINE,
               "--dev-label", DEV, "--dev-model", MODEL, "--dev-mode", "super",
               "--base-label", opponent, *flags(opponent),
               "--book", "bench/final50.txt", "--seed", "701", "--games", "100",
               "--movetime", "20", "--hash", "16", "--jobs", str(jobs),
               "--no-feed", "--no-adjudication", "--max-plies", "300"]
        # Never replace an existing match log. Only a proven pre-test failure
        # can be retried, before OpenBench allocates an ID.
        with path.open("x", encoding="utf8") as log:
            status = subprocess.call(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)
        if not status:
            print(validate(opponent)["results"], flush=True)
            return
        if attempt == 2 or not archive_startup_failure(path):
            raise RuntimeError(path.read_text(encoding="utf8").splitlines()[-12:])
        time.sleep(30)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs", type=int, choices=range(1, 9), default=8)
    cli.add_argument("--status", action="store_true")
    opts = cli.parse_args()
    done = list(completed())
    print("Completed", len(done), "of 24 (2 archived):", [t["results"]["id"] for t in done], flush=True)
    if not opts.status:
        OUT.mkdir(parents=True, exist_ok=True)
        for opponent in SCHEDULE:
            launch(opponent, opts.jobs)
        assert len(list(completed())) == 24
        print("All 22 active Super Blind legs complete plus 2 archived", flush=True)
