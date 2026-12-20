"""Six matched OpenBench controls for the blind model's own four-ply predictor.

Run bench/super_blind.py --jobs 4 to play outstanding pairs. Supply --check
to re-verify all files without launching games. Scores are Super Blind's.
"""
import argparse
from array import array
from collections import Counter
import json
import math
import os
from pathlib import Path
from statistics import mean
import subprocess
import sys
import time

from search384_matches import HERE, ROOT, RUNS, digest, options, schedule, snapshot

ENGINE = ROOT / "engine/super384.exe"
BLIND = ROOT / "models/blind-jepa384-million/blind-jepa.nnue"
NAMED = ROOT / "models/dozen-million/dozen.nnue"
LIVE = ROOT / "models/super-blind384/live.nnue"
SUPER = ROOT / "models/super384/live.nnue"
DEV = "Super Blind JEPAfish"
OPPONENTS = {
    "blind": ("Blind JEPAfish", BLIND, "tuned"),
    "super": ("Super JEPAfish", SUPER, "super"),
    "fixed": ("Blind fixed window", BLIND, "fixed"),
}
CASES = {f"super-blind-{opponent}-{tc}": (opponent, tc)
         for tc in ("nodes", "time") for opponent in OPPONENTS}
ENV = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONUTF8="1")


def read(path):
    return json.loads(path.read_bytes())


def verify_inputs(create=False):
    a, b = [read(model.with_suffix(".json")) for model in (BLIND, NAMED)]
    assert a["training_games"] == 1_000_000 and a["width_per_side"] == 192
    assert a["mode"] == "jepa" and a["horizon"] == 4 and a["explicit_per_side"] == 0
    assert a["concept_supervision"] is False and a["concept_outputs_valid"] is False
    assert a["named_terms"] == {} and a["general_joint_per_side"] == 192
    for key in ("training_games", "training_positions", "initial_sha256", "width_per_side",
                "mask_fraction", "seed", "epochs", "batch", "horizon", "temporal_weight"):
        assert a[key] == b[key], key
    assert a["predictor_sha256"] != b["predictor_sha256"] and a["sha256"] != b["sha256"]
    assert not BLIND.with_suffix(".nnue.pred").exists()
    for src, target, metadata in ((BLIND, LIVE, a), (NAMED, SUPER, b)):
        for source, dest, key, n in (
                (src, target, "sha256", 151113),
                (src.with_suffix(".predictor"), target.with_suffix(".nnue.pred"), "predictor_sha256", 49600)):
            assert digest(source) == metadata[key] and source.stat().st_size == n * 4
            floats = array("f", source.read_bytes())
            assert all(map(math.isfinite, floats))
            if source == BLIND:
                # The 8 reporting rows and their biases are placeholders, never concepts.
                assert not any(floats[769*192+384:-9]) and not any(floats[-8:])
            if create and target == LIVE and not dest.exists():
                dest.parent.mkdir(exist_ok=True)
                with dest.open("xb") as handle:
                    handle.write(source.read_bytes())
            assert digest(dest) == metadata[key]


def setup(key, jobs):
    rival, tc = CASES[key]
    label, model, mode = OPPONENTS[rival]
    return ["--engine", str(ENGINE), "--dev-label", DEV, "--base-label", label,
            "--dev-model", str(LIVE), "--dev-mode", "super", "--base-model", str(model),
            "--base-mode", mode, "--book", str(ROOT / "bench/final50.txt"),
            "--games", "100", "--seed", "701", "--hash", "16", "--jobs", str(jobs),
            "--no-feed", "--no-adjudication", "--max-plies", "300",
            *(["--nodes", "8000"] if tc == "nodes" else ["--movetime", "20"])]


def audit(test):
    for attempt in range(6):
        result = subprocess.run([sys.executable, "-B", "bench/audit.py", str(test)], cwd=ROOT,
                                env=ENV, capture_output=True)
        if not result.returncode:
            assert result.stdout.startswith(f"#{test} verified 100 legal games, 50 paired starts".encode())
            return result.stdout
        if attempt == 5:
            raise RuntimeError(result.stderr)
        time.sleep(4)


def summarize(trial):
    result, cfg = trial["results"], trial["config"]
    data = dict(result, scorePct=100*(result["wins"]+.5*result["draws"])/result["games"])
    reports = [[], []]
    for game in range(1, 101):
        replay = read(RUNS / f"replays/{result['id']}-{game}.json")
        assert replay["testId"] == result["id"] and replay["gameNumber"] == game
        for ply, frame in enumerate(replay["frames"][:-1]):
            v = frame["engines"][ply % 2]
            if not v:
                continue
            assert v["ply"] == ply
            reports[(ply + game - 1) % 2].append(v)
    for side, values in zip(("dev", "base"), reports):
        mode = cfg[side + "_mode"]
        assert values and all(v["mode"] == mode for v in values)
        assert all(v["predictions"] == int(mode == "super") for v in values)
        if cfg[side + "_label"] != "Super JEPAfish":
            assert all(v["current"] == [[0, 0]] * 4 for v in values)
        windows = Counter(v["windowCp"] for v in values)
        assert windows.keys() <= {"super": {20, 40, 60}, "fixed": {40}, "tuned": {0}}[mode]
        wall = sum(p[side + "_wall_ns"] for p in trial["pairs"])
        stats = dict(moves=len(values), ms=round(wall / 1e6 / len(values), 5),
                     nps=round(sum(v["nodes"] for v in values) * 1e9 / wall),
                     windowCpCounts={str(k): v for k, v in sorted(windows.items())})
        for field in ("depth", "nodes", "predictions", "attempts", "retries"):
            stats[field] = round(mean(v[field] for v in values), 4)
        data[side + "Stats"] = stats
    return data


def process(key, jobs, check):
    args = setup(key, jobs)
    parsed = options(args)
    log = HERE / (key + ".log")
    if not log.exists():
        if check:
            raise FileNotFoundError(log)
        print(time.ctime(), "Playing", key, flush=True)
        with log.open("x", encoding="utf8") as handle:
            subprocess.run([sys.executable, "-B", "-u", "bench/run.py", *args], cwd=ROOT,
                           env=ENV, stdout=handle, stderr=subprocess.STDOUT, check=True)
    result = json.loads(log.read_text(encoding="utf8").splitlines()[-1])
    test = result["id"]
    trial = read(RUNS / f"match-{test}.json")
    c, h = trial["config"], trial["sha256"]
    assert trial["results"] == result and result["games"] == 100 and not result["error"]
    assert (result["dev"], result["base"]) == (parsed.dev_label, parsed.base_label)
    assert result["tc"] == c["tc"] == c["base_tc"] == parsed.tc
    for name in ("dev_label", "base_label", "dev_mode", "base_mode", "hash", "seed", "games",
                 "movetime", "nodes", "no_adjudication", "no_feed", "max_plies"):
        assert c[name] == getattr(parsed, name), name
    assert len(trial["pairs"]) == 50 and trial["openings"] == [op for op, _ in schedule(parsed)]
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    expected = dict(engine=digest(ENGINE), book=digest(parsed.book), dev=digest(LIVE),
                    dev_pred=digest(LIVE.with_suffix(".nnue.pred")), base=digest(parsed.base_model))
    if parsed.base_mode == "super":
        expected["base_pred"] = digest(SUPER.with_suffix(".nnue.pred"))
    assert h == expected
    proof = HERE / (key + ".verified")
    summary = HERE / (key + ".json")
    if not check and not proof.exists():
        stamp = audit(test)
        data = summarize(trial)
        snapshot(summary, data)
        with proof.open("xb") as dest:
            dest.write(stamp)
    else:
        data = summarize(trial)
        assert read(summary) == data
    assert proof.read_bytes().startswith(f"#{test} verified 100 legal games, 50 paired starts".encode())
    print(data, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs", type=int, choices=(4, 5, 6), default=4)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--case", choices=CASES)
    opts = cli.parse_args()
    verify_inputs(create=not opts.check)
    HERE.mkdir(exist_ok=True)
    for case in ([opts.case] if opts.case else CASES):
        process(case, opts.jobs, opts.check)
