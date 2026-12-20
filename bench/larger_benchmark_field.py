"""Play just the four missing matches for the historic million-game NNUE.

The raw developer label remains Benchmark NNUE for compatibility with the
earlier OpenBench records. The Arena displays this checkpoint as Large NNUE
Benchmark. Run --status for manifest checks only, --jobs 5 to play.
"""
import argparse
import json
import os
import subprocess
import sys
import time

from classical_field import CLASSICAL, ENGINE as RULE_ENGINE, SCHEDULE as ROSTER, flags as field_flags
from four_arena import BIG, CONTROL, ROOT, digest, read_manifest
from lewm_field import LEWM
from policy_field import SEARCHLESS, ORACLE
from super_field import BENCHMARK, SUPER
from super_benchmark_field import SUPER_BENCHMARK
from super_blind_field import BLIND, SUPER_BLIND, archive_startup_failure, capacity

OUT = ROOT / "runs/larger-benchmark-field"
DEV = CONTROL
ENGINE = "engine/jepa.exe"
MODEL = "models/million-baseline.nnue"
MODE = "tuned"
WEIGHTS = "c7cf51e7c0c516d4c253f23f4123f0628123dd266ac3519780f76adecd7a4802"
BINARY = "947d7efb08da78988fffc82d3a684f94a134d461d0498bea68f2ac10f15d9307"
PRIOR = {
    269: "ChessJEPA Difference", 276: "Stockfish 19", 279: "Arasan 26.1",
    280: "Berserk 14", 283: "Koivisto 9", 284: "Smallbrain 7",
    287: "TinyPawn David", 288: "TinyPawn Goliath", 291: "Stockfish 16",
    292: "PlentyChess 8", 295: "Reckless 0.9.0", 296: "Stormphrax 8",
    299: "RubiChess 20240817", 300: "Weiss 2", 303: "Lc0 0.32.1",
    304: "ChessDux", 308: LEWM, 524: BIG, 546: BENCHMARK,
    578: BLIND, 600: "Blind Benchmark NNUE", 632: SUPER, 695: SUPER_BLIND,
}
SCHEDULE = [SUPER_BENCHMARK, CLASSICAL, SEARCHLESS, ORACLE]
assert len(set(PRIOR.values()) | set(SCHEDULE)) == 27
assert set(PRIOR.values()) | set(SCHEDULE) == set(ROSTER) | {CLASSICAL}


def flags(opponent):
    if opponent == CLASSICAL:
        return ["--base-engine", RULE_ENGINE]
    return field_flags(opponent)


def logname(opponent):
    return OUT / f"leg-{SCHEDULE.index(opponent):02}.log"


def verify_inputs():
    model = ROOT / MODEL
    meta = read_manifest(model.with_suffix(".json"))
    assert digest(ENGINE) == BINARY and digest(MODEL) == WEIGHTS
    assert model.stat().st_size == 805924 and not model.with_suffix(".nnue.pred").exists()
    assert meta["kind"] == "baseline" and meta["je_p_weight"] == 0
    assert meta["training_positions"] == 54759348 and meta["epochs"] == 10
    assert meta["streaming"]["first_shard"] == 4 and meta["streaming"]["end_exclusive"] == 2004


def validate(key):
    if key in PRIOR:
        test = key
        opponent = PRIOR[key]
    else:
        opponent = key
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
    assert r["id"] == test and (r["dev"], r["base"]) == (c["dev_label"], c["base_label"])
    assert c["games"] == r["games"] == r["wins"] + r["draws"] + r["losses"] == 100 and not r["error"]
    assert r["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    assert trial["openings"] == read_manifest(ROOT / "runs/match-552.json")["openings"]
    if key in PRIOR and test > 308:
        # The six 384-family trials launched this exact evaluator as a rival.
        assert (r["dev"], r["base"]) == (opponent, DEV)
        assert h["base"] == BINARY and h["base_Model"] == WEIGHTS
        assert c["base_mode"] == "external" and "base_Model_pred" not in h
        assert c["base_option"] == ["Model=../" + MODEL, "Mode=tuned"]
    else:
        label = "Benchmark NNUE (supplement)" if test == 308 else DEV
        assert (r["dev"], r["base"]) == (label, opponent)
        assert h["engine"] == BINARY and h["dev"] == WEIGHTS and "dev_pred" not in h
        assert c["dev_mode"] == MODE and c["base_mode"] == "external"
        args = flags(opponent)
        assert h["base"] == digest(args[1]) and c["base_option"] == args[3::2]
    if key not in PRIOR:
        assert r == result and test not in PRIOR
        if opponent == CLASSICAL:
            assert c["base_uci"]["name"] == CLASSICAL and "base_Model" not in h
        else:
            model = args[3].removeprefix("Model=../")
            assert h["base_Model"] == digest(model)
            if opponent == ORACLE:
                assert h["base_Model_pred"] == digest(model + ".pred")
            else:
                assert "base_Model_pred" not in h
    return trial


def verified_prior():
    """All reused trials. Existing field loaders already count these 23."""
    verify_inputs()
    for key in PRIOR:
        yield validate(key)


def completed():
    """Only the four newly scheduled matches, avoiding duplicate field rows."""
    verify_inputs()
    for opponent in SCHEDULE:
        trial = validate(opponent)
        if trial:
            yield trial


def launch(opponent, limit):
    assert opponent in SCHEDULE and opponent not in PRIOR.values()
    if validate(opponent):
        return
    path = logname(opponent)
    archive_startup_failure(path)
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONUTF8="1")
    for attempt in range(3):
        jobs = capacity(opponent, limit)
        cmd = [sys.executable, "-B", "-u", "bench/run.py", "--engine", ENGINE,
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
    cli.add_argument("--jobs", type=int, choices=range(1, 9), default=5)
    cli.add_argument("--status", action="store_true")
    opts = cli.parse_args()
    prior = list(verified_prior())
    done = list(completed())
    print("Reusing", len(prior), "historical matches. New", len(done), "of 4:",
          [t["results"]["id"] for t in done], flush=True)
    if not opts.status:
        OUT.mkdir(parents=True, exist_ok=True)
        for opponent in SCHEDULE:
            launch(opponent, opts.jobs)
        assert len(list(completed())) == 4
        print("All 27 Large NNUE Benchmark pairings complete", flush=True)
