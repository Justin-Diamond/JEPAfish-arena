"""Audit and score completed Stockfish 19 (2400) pairings without playing games.

Run with --watch while stockfish2400_field.py is active. --check validates only
saved results and --final requires coverage of every scheduled opponent.
"""
import argparse
import json
import os
import time

for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[variable] = "1"

import acpl
import four_judge
import stockfish2400_field as field
from expanded_results import judge
from super_field_audit import judge_slot, summaries


READY = field.OUT / "ready"
JUDGE = four_judge.OUT
OPPONENTS = {field.SUPER, *field.SCHEDULE}


def ready():
    for path in sorted(READY.glob("*.txt"), key=lambda p: int(p.stem)):
        # The schedule writes the ID after the full manifest has been validated.
        text = path.read_text(encoding="utf-8-sig").strip()
        if text:
            assert text == path.stem, path
            yield int(text)


def inspect(test, sf_hash, jobs, check):
    trial = json.loads((field.ROOT / f"runs/match-{test}.json").read_bytes())
    result, config = trial["results"], trial["config"]
    limited, rival = ("base", "dev") if test == 840 else ("dev", "base")
    opponent = result[rival]
    assert opponent in OPPONENTS and result[limited] == field.PLAYER
    assert field.validate(opponent) == trial
    assert config[limited + "_mode"] == "external"
    assert config[limited + "_option"] == field.OPTIONS
    assert trial["sha256"][limited] == sf_hash

    stamp = JUDGE / f"{test}.verified"
    if not check and not stamp.exists():
        # Use the same Stockfish 19 judge and checkpointing as the original pool.
        with judge_slot():
            four_judge.one(test, jobs)
    assert stamp.read_bytes().startswith(f"#{test} verified 100 legal games, 50 paired starts,".encode())
    scored, verified = judge(trial, {"Stockfish 19": {"base": sf_hash}}, True, JUDGE)
    assert verified and scored["inputs"]["method"]["options"] == acpl.OPTIONS
    # Verify orientation, opening order, replay hashes, telemetry and active modes.
    data = summaries(trial, scored)
    for side in (limited, rival):
        data[side + "Stats"].update(acpl=scored[side]["acpl"], n=scored[side]["n"])
    print(time.ctime(), "Verified", json.dumps(data, ensure_ascii=False), flush=True)
    return opponent


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for match validation")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--jobs", type=int, default=2, choices=range(1, 9))
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    sf_hash = acpl.hash_file(acpl.STOCKFISH)
    seen = {}
    while True:
        for test in ready():
            if test in seen:
                continue
            opponent = inspect(test, sf_hash, args.jobs, args.check)
            assert opponent not in seen.values(), (test, opponent)
            seen[test] = opponent
            print(f"{len(seen)}/{len(OPPONENTS)} pairings audited and judged", flush=True)
        missing = OPPONENTS.difference(seen.values())
        if not missing or not args.watch:
            if args.final and missing:
                parser.error(f"Missing pairings for {sorted(missing)}")
            break
        time.sleep(4)


if __name__ == "__main__":
    main()
