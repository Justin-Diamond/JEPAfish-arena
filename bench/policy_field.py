"""Matched MT=20 field for Searchless JEPAfish and multi-horizon Oracle.

Run --jobs 4 to start unplayed pairs, --status to inspect only. The original
five time-controlled matches retain their literal labels and OpenBench IDs.
The independent watcher audits, judges and publishes results.
"""
import argparse
import json
import os
import subprocess
import sys
import time

from four_arena import BIG, CLASSIC, CONTROL, GPU, LARGE, NETS, OLD, PLAYERS, ROOT, digest, read_manifest, ready
from lewm_field import LEWM, verify_source
from super_field import SUPER, SUPER_ENGINE, MODEL as SUPER_MODEL
from super_blind_field import (SUPER_BLIND, MODEL as BLIND_MODEL, capacity, archive_startup_failure,
                               flags as ordinary_flags)

OUT = ROOT / "runs/policy-field"
SEARCHLESS, ORACLE = "Searchless JEPAfish", "Oracle JEPAfish"
DUX = "ChessDux"
PLAY = {
    SEARCHLESS: ("engine/searchless384.exe", NETS[BIG], "greedy"),
    ORACLE: ("engine/oracle384.exe", "models/oracle384/live.nnue", "multioracle"),
}
PRIOR = {566: "greedy-tuned-time", 570: "greedy-gpt-time",
         602: "multioracle-greedy-time", 606: "multioracle-tuned-time",
         611: "multioracle-gpt-time"}
REUSED = {566: (SEARCHLESS, BIG), 570: (SEARCHLESS, DUX),
          602: (ORACLE, SEARCHLESS), 606: (ORACLE, BIG), 611: (ORACLE, DUX)}
FIELD = [p for p in PLAYERS if p != LARGE] + [SUPER, SUPER_BLIND]
FIELD += [p for p in OLD if p not in (CLASSIC, CONTROL, GPU)] + [GPU, LEWM]
SCHEDULE = [(dev, opponent) for opponent in FIELD if opponent not in (BIG, DUX) for dev in PLAY]
assert len(set(FIELD)) == 23 and len(SCHEDULE) == 42
assert len({frozenset(p) for p in (*REUSED.values(), *SCHEDULE)}) == 47


def flags(opponent):
    if opponent in (SUPER, SUPER_BLIND):
        model = SUPER_MODEL if opponent == SUPER else BLIND_MODEL
        return ["--base-engine", SUPER_ENGINE, "--base-option", "Model=../" + model,
                "--base-option", "Mode=super"]
    return ordinary_flags(opponent)


def logname(pair):
    return OUT / f"leg-{SCHEDULE.index(pair):02}.log"


def validate(key):
    """Accept either an archived test ID or a new (developer, opponent) pair."""
    if key in PRIOR:
        dev, opponent = REUSED[key]
        path = ROOT / "runs/super384" / PRIOR[key]
        assert path.with_suffix(".verified").read_bytes().startswith(
            f"#{key} verified 100 legal games, 50 paired starts".encode())
        result = read_manifest(path.with_suffix(".json"))
        assert result["id"] == key
    else:
        dev, opponent = key
        path = logname(key)
        if not path.exists():
            return None
        lines = path.read_text(encoding="utf8").splitlines()
        if not lines or not lines[-1].startswith("{") or not lines[-1].endswith("}"):
            return None
        result = json.loads(lines[-1])
    trial = read_manifest(ROOT / f"runs/match-{result['id']}.json")
    r, c, h = trial["results"], trial["config"], trial["sha256"]
    assert all(result[k] == v for k, v in r.items())
    raw = "JEPAfish" if key in (566, 606) else opponent
    assert (r["dev"], r["base"]) == (c["dev_label"], c["base_label"]) == (dev, raw)
    assert c["games"] == r["games"] == 100 and not r["error"]
    assert r["tc"] == c["tc"] == c["base_tc"] == "MT=20" and c["movetime"] == 20
    assert c["hash"] == 16 and c["max_plies"] == 300 and c["no_adjudication"] and c["no_feed"]
    assert c["book"] == "final50.txt" and c["seed"] == 701 and h["book"] == digest("bench/final50.txt")
    assert len(trial["pairs"]) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    engine, model, mode = PLAY[dev]
    assert c["dev_mode"] == mode and h["engine"] == digest(engine)
    assert h["dev"] == digest(model) == digest(NETS[BIG])
    if dev == ORACLE:
        assert h["dev_pred"] == digest(model + ".pred")
    else:
        assert "dev_pred" not in h
    if key == 602:
        assert c["base_mode"] == "greedy" and h["base"] == h["dev"] and "base_pred" not in h
    else:
        args = flags(opponent)
        assert c["base_mode"] == "external" and c["base_option"] == args[3::2]
        assert h["base"] == digest(args[1])
        if opponent in NETS:
            assert h["base_Model"] == digest(NETS[opponent]) and "base_Model_pred" not in h
        if opponent in (SUPER, SUPER_BLIND):
            path = SUPER_MODEL if opponent == SUPER else BLIND_MODEL
            assert h["base_Model"] == digest(path) and h["base_Model_pred"] == digest(path + ".pred")
        if opponent == LEWM:
            assert c["base_uci"]["name"] == "LeWM-Chess v2"
        if opponent == DUX:
            assert h["base_bin"] == digest(".rivals/chessgpt/chessgpt.bin")
    return trial


def completed():
    """Original manifest objects for the 47 unique policy pairings."""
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


def launch(pair, limit):
    if validate(pair):
        return
    dev, opponent = pair
    assert ready(BIG) and (opponent not in NETS or ready(opponent))
    engine, model, mode = PLAY[dev]
    worker = "bench/run.py"
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONUTF8="1")
    if opponent == LEWM:
        assert verify_source() == read_manifest(ROOT / "bench/lewm/result.json")["opponentFiles"]
        worker = "bench/lewm_field.py"
        env["JEPAFISH_LEWM_WORKER"] = "1"
        limit = min(limit, 3)
    path = logname(pair)
    archive_startup_failure(path)
    for attempt in range(3):
        jobs = capacity(opponent, limit)
        cmd = [sys.executable, "-B", "-u", worker, "--engine", engine,
               "--dev-label", dev, "--dev-model", model, "--dev-mode", mode,
               "--base-label", opponent, *flags(opponent),
               "--book", "bench/final50.txt", "--seed", "701", "--games", "100",
               "--movetime", "20", "--hash", "16", "--jobs", str(jobs),
               "--no-feed", "--no-adjudication", "--max-plies", "300"]
        with path.open("x", encoding="utf8") as log:
            status = subprocess.call(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)
        if not status:
            print(validate(pair)["results"], flush=True)
            return
        if attempt == 2 or not archive_startup_failure(path):
            raise RuntimeError(path.read_text(encoding="utf8").splitlines()[-12:])
        time.sleep(30)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs", type=int, choices=range(1, 8), default=4)
    cli.add_argument("--status", action="store_true")
    opts = cli.parse_args()
    done = list(completed())
    print("Completed", len(done), "of 47:", [t["results"]["id"] for t in done], flush=True)
    if not opts.status:
        OUT.mkdir(parents=True, exist_ok=True)
        for matchup in SCHEDULE:
            launch(matchup, opts.jobs)
        assert len(list(completed())) == 47
        print("All 47 policy matches complete", flush=True)
