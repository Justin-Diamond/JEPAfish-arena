"""Complete the fixed-window Super Benchmark NNUE field at MT=20.

Run --jobs 4 to launch pending legs, or --status for verification alone.
The earlier Super JEPAfish match remains in its original orientation.
No retraining or predictor is needed. Audits and publication run separately.
"""
import argparse
import json
import os
import subprocess
import sys
import time

from four_arena import BIG, GPU, NETS, ROOT, digest, read_manifest, ready
from lewm_field import LEWM, verify_source
from policy_field import FIELD, PLAY, flags as field_flags
from super_blind_field import SUPER_BLIND, MODEL as BLIND_MODEL, capacity, archive_startup_failure
from super_field import BENCHMARK, SUPER, SUPER_ENGINE, MODEL as SUPER_MODEL

OUT = ROOT / "runs/super-benchmark-field"
SUPER_BENCHMARK = DEV = "Super Benchmark NNUE"
ENGINE, MODEL, MODE = SUPER_ENGINE, NETS[BENCHMARK], "fixed"
PRIOR = {573: "superbench"}
SCHEDULE = [*PLAY, BENCHMARK, BIG]
SCHEDULE += [name for name in FIELD if name not in (BENCHMARK, BIG, SUPER)]
assert len(SCHEDULE) == 24 and set(SCHEDULE) | {SUPER} == set(FIELD) | set(PLAY)
assert DEV not in SCHEDULE and SCHEDULE[-2:] == [GPU, LEWM]


def verify_weights():
    assert ready(BENCHMARK)
    meta = read_manifest((ROOT / MODEL).with_suffix(".json"))
    assert meta["mode"] == "baseline" and meta["concept_supervision"]
    assert meta["width_per_side"] == 192 and meta["explicit_per_side"] == 12
    assert (meta["seed"], meta["epochs"], meta["batch"]) == (42, 10, 8192)
    assert not meta.get("predictor_sha256") and not (ROOT / (MODEL + ".pred")).exists()


def flags(opponent):
    if opponent in PLAY:
        engine, model, mode = PLAY[opponent]
        return ["--base-engine", engine, "--base-option", "Model=../" + model,
                "--base-option", "Mode=" + mode]
    return field_flags(opponent)


def logname(opponent):
    return OUT / f"leg-{SCHEDULE.index(opponent):02}.log"


def validate(opponent):
    """Read only closed results and preserve the orientation of trial 573."""
    if opponent == SUPER or opponent in PRIOR:
        path = ROOT / "runs/super384" / PRIOR[573]
        assert path.with_suffix(".verified").read_bytes().startswith(
            b"#573 verified 100 legal games, 50 paired starts")
        result = read_manifest(path.with_suffix(".json"))
        assert result["id"] == 573 and result["baseStats"]["predictions"] == 0
        labels = (SUPER, DEV)
        side = "base"
    else:
        path = logname(opponent)
        if not path.exists():
            return None
        lines = path.read_text(encoding="utf8").splitlines()
        if not lines or not lines[-1].startswith("{") or not lines[-1].endswith("}"):
            return None
        result = json.loads(lines[-1])
        labels = (DEV, opponent)
        side = "dev"
    trial = read_manifest(ROOT / f"runs/match-{result['id']}.json")
    r, c, h = trial["results"], trial["config"], trial["sha256"]
    assert all(result[k] == v for k, v in r.items())
    assert (r["dev"], r["base"]) == (c["dev_label"], c["base_label"]) == labels
    assert c["games"] == r["games"] == 100 and not r["error"]
    assert r["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    assert c[side + "_mode"] == MODE and h["engine"] == digest(ENGINE)
    assert h[side] == digest(MODEL) and side + "_pred" not in h
    if side == "base":
        assert c["dev_mode"] == "super" and h["dev"] == digest(SUPER_MODEL)
        assert h["dev_pred"] == digest(SUPER_MODEL + ".pred")
    else:
        args = flags(opponent)
        assert c["base_mode"] == "external" and c["base_option"] == args[3::2]
        assert h["base"] == digest(args[1])
        if opponent in NETS or opponent in PLAY or opponent == SUPER_BLIND:
            model = args[3].removeprefix("Model=../")
            assert h["base_Model"] == digest(model)
            if opponent == SUPER_BLIND:
                assert model == BLIND_MODEL
            if args[5] in ("Mode=multioracle", "Mode=super"):
                assert h["base_Model_pred"] == digest(model + ".pred")
            else:
                assert "base_Model_pred" not in h
        if opponent == LEWM:
            assert c["base_uci"]["name"] == "LeWM-Chess v2"
    return trial


def completed():
    """Yield the 25 original manifests once each, including reversed #573."""
    verify_weights()
    reference = read_manifest(ROOT / "runs/match-552.json")["openings"]
    seen = set()
    for key in (*PRIOR, *SCHEDULE):
        trial = validate(key)
        if trial:
            assert trial["openings"] == reference
            test = trial["results"]["id"]
            assert test not in seen
            seen.add(test)
            yield trial


def launch(opponent, limit):
    if validate(opponent):
        return
    assert opponent in SCHEDULE
    verify_weights()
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
        cmd = [sys.executable, "-B", "-u", worker, "--engine", ENGINE,
               "--dev-label", DEV, "--dev-model", MODEL, "--dev-mode", MODE,
               "--base-label", opponent, *flags(opponent),
               "--book", "bench/final50.txt", "--seed", "701", "--games", "100",
               "--movetime", "20", "--hash", "16", "--jobs", str(jobs),
               "--no-feed", "--no-adjudication", "--max-plies", "300"]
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
    print("Completed", len(done), "of 25:", [t["results"]["id"] for t in done], flush=True)
    if not opts.status:
        OUT.mkdir(parents=True, exist_ok=True)
        for matchup in SCHEDULE:
            launch(matchup, opts.jobs)
        assert len(list(completed())) == 25
        print("All 25 Super Benchmark NNUE matches complete", flush=True)
