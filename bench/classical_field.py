"""Classical Benchmark versus each of the 26 active Arena entrants.

Use --status for read-only validation and --jobs 4 for the remaining legs.
The dedicated executable is a standalone UCI engine. It never receives a
Model option or a placeholder network. Both engine slots use external UCI.
"""
import argparse
import json
import os
import subprocess
import sys
import time

from four_arena import BIG, GPU, NETS, ROOT, digest, read_manifest, ready
from lewm_field import LEWM, verify_source
from super_benchmark_field import (DEV as SUPER_BENCHMARK, ENGINE as WINDOW_ENGINE,
                                   MODEL as BENCHMARK_MODEL, SCHEDULE as ACTIVE,
                                   flags as field_flags)
from super_blind_field import capacity, archive_startup_failure
from super_field import BENCHMARK, SUPER

OUT = ROOT / "runs/classical-field"
CLASSICAL = DEV = "Classical Benchmark"
ENGINE = "engine/classical384.exe"
PRIOR = {}
FIRST = [SUPER_BENCHMARK, SUPER, BENCHMARK, BIG, "TinyPawn David", "TinyPawn Goliath"]
SCHEDULE = FIRST + [op for op in ACTIVE if op not in FIRST]
assert len(SCHEDULE) == len(set(SCHEDULE)) == 26 and SCHEDULE[-2:] == [GPU, LEWM]
assert set(SCHEDULE) == set(ACTIVE) | {SUPER, SUPER_BENCHMARK}


def verify_engine():
    """Probe both colors through the same UCI-to-replay path before any games."""
    import chess
    import chess.engine
    from run import report

    with chess.engine.SimpleEngine.popen_uci(str(ROOT / ENGINE), cwd=str((ROOT / ENGINE).parent),
                                            timeout=30) as uci:
        assert uci.id["name"] == DEV and "Model" not in uci.options
        uci.configure({"Threads": 1, "Hash": 16})
        # e2-e4 increases pawn placement by 20 cp. ...Nf6 adds 30 cp to Black.
        board = chess.Board()
        for move, expected in (("e2e4", 20), ("g8f6", -10)):
            board.push_uci(move)
            sample = uci.play(board, chess.engine.Limit(time=.020), info=chess.engine.INFO_ALL)
            data = report(board, sample.move, sample.info, external=True, classical=True)
            assert data["mode"] == "external" and data["rulesCp"] == expected
            assert data["windowCp"] == 40 and type(data["attempts"]) is int
            assert type(data["retries"]) is int and 0 <= data["tt"] <= 100
        print("Classical UCI verified for both colors, fixed 40 cp windows", flush=True)


def flags(opponent):
    if opponent == SUPER_BENCHMARK:
        return ["--base-engine", WINDOW_ENGINE, "--base-option", "Model=../" + BENCHMARK_MODEL,
                "--base-option", "Mode=fixed"]
    return field_flags(opponent)


def logname(opponent):
    return OUT / f"leg-{SCHEDULE.index(opponent):02}.log"


def validate(opponent):
    """Check the immutable trial, engine and network identities and settings."""
    path = logname(opponent)
    if not path.exists():
        return None
    lines = path.read_text(encoding="utf8").splitlines()
    if not lines or not lines[-1].startswith("{") or not lines[-1].endswith("}"):
        return None
    result = json.loads(lines[-1])
    trial = read_manifest(ROOT / f"runs/match-{result['id']}.json")
    r, c, h = trial["results"], trial["config"], trial["sha256"]
    assert r == result and (r["dev"], r["base"]) == (c["dev_label"], c["base_label"]) == (DEV, opponent)
    assert c["games"] == r["games"] == r["wins"] + r["draws"] + r["losses"] == 100 and not r["error"]
    assert r["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    assert c["engine"] is None and c["dev_mode"] == c["base_mode"] == "external"
    assert c["dev_engine"] == (ROOT / ENGINE).name and h["dev"] == digest(ENGINE)
    assert c["dev_uci"]["name"] == DEV
    assert c["dev_model"] is None and c["dev_option"] == []
    assert c["dev_config"] == {"Threads": 1, "Hash": 16}
    assert not any(k.startswith("dev_") for k in h)
    args = flags(opponent)
    assert h["base"] == digest(args[1]) and c["base_option"] == args[3::2]
    if len(args) > 2 and args[3].startswith("Model=../"):
        model = args[3].removeprefix("Model=../")
        assert h["base_Model"] == digest(model)
        if args[5] in ("Mode=multioracle", "Mode=super"):
            assert h["base_Model_pred"] == digest(model + ".pred")
        else:
            assert "base_Model_pred" not in h
    if opponent == LEWM:
        assert c["base_uci"]["name"] == "LeWM-Chess v2"
    return trial


def completed():
    """Return only complete, validated match manifests, in schedule order."""
    reference = read_manifest(ROOT / "runs/match-552.json")["openings"]
    seen = set()
    for opponent in SCHEDULE:
        trial = validate(opponent)
        if trial:
            assert trial["openings"] == reference
            test = trial["results"]["id"]
            assert test not in seen
            seen.add(test)
            yield trial


def launch(opponent, limit):
    if validate(opponent):
        return
    assert (ROOT / ENGINE).is_file()
    assert opponent not in NETS or ready(opponent)
    worker = "bench/run.py"
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONUTF8="1")
    if opponent == LEWM:
        assert verify_source() == read_manifest(ROOT / "bench/lewm/result.json")["opponentFiles"]
        worker = "bench/lewm_field.py"
        env["JEPAFISH_LEWM_WORKER"] = "1"
        limit = min(limit, 3)
    path = logname(opponent)
    archive_startup_failure(path)
    for attempt in range(3):
        jobs = capacity(opponent, limit)
        cmd = [sys.executable, "-B", "-u", worker, "--dev-engine", ENGINE,
               "--dev-label", DEV, "--base-label", opponent, *flags(opponent),
               "--book", "bench/final50.txt", "--seed", "701", "--games", "100",
               "--movetime", "20", "--hash", "16", "--jobs", str(jobs),
               "--no-feed", "--no-adjudication", "--max-plies", "300"]
        # Once a test has started its exclusive log prevents any relaunch.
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
    cli.add_argument("--jobs", type=int, choices=range(1, 9), default=4)
    cli.add_argument("--status", action="store_true")
    opts = cli.parse_args()
    done = list(completed())
    print("Completed", len(done), "of 26:", [t["results"]["id"] for t in done], flush=True)
    if not opts.status:
        verify_engine()
        OUT.mkdir(parents=True, exist_ok=True)
        for opponent in SCHEDULE:
            launch(opponent, opts.jobs)
        assert len(list(completed())) == 26
        print("All 26 Classical Benchmark matches complete", flush=True)
