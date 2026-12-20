"""Check the 23 archived Large NNUE Benchmark matches and judge only its four new ones.

Use --watch while larger_benchmark_field.py runs. Use --check --final to verify
all 27 pairings without writing files, starting engines or replaying games.
"""
import argparse
from hashlib import sha256
import json
import time

import super_field_audit as audit
import larger_benchmark_field as field


def validate(trial, directory, stockfish):
    result = trial["results"]
    test = result["id"]
    proof = (directory / f"{test}.verified").read_bytes()
    assert proof.startswith(f"#{test} verified 100 legal games, 50 paired starts,".encode())
    wdl = [result[key] for key in ("wins", "draws", "losses")]
    assert f"W/D/L {wdl}".encode() in proof
    scored = audit.read(directory / f"{test}.json")
    assert scored["complete"] and scored["test_id"] == test
    assert scored["games"] == len(scored["records"]) == result["games"] == 100
    assert scored["tc"] == scored["base_tc"] == result["tc"] == "MT=20"
    inputs = scored["inputs"]
    assert inputs["match_sha256"] == audit.acpl.hash_file(field.ROOT / f"runs/match-{test}.json")
    assert inputs["method"] == dict(version=1, judge="Stockfish 19", judge_sha256=stockfish,
                                    options=audit.acpl.OPTIONS, nodes=12000, cap_cp=1000,
                                    python_chess=audit.acpl.chess.__version__)
    for side in audit.SIDES:
        assert scored[side] == audit.acpl.metrics(scored["records"], side, result[side])
    return scored, proof


def historical(stockfish):
    seen = set()
    for trial in field.verified_prior():
        test = trial["results"]["id"]
        assert test in field.PRIOR and test not in seen
        directory = field.ROOT / "runs/million-judge" if test < 308 else audit.JUDGE
        scored, _ = validate(trial, directory, stockfish)
        digest = sha256()
        for num, record in enumerate(scored["records"], 1):
            assert record["game"] == num and record["opening"] == trial["openings"][(num - 1) // 2]
            digest.update(audit.acpl.hash_file(audit.acpl.replay_path(test, num)).encode())
        assert digest.hexdigest() == scored["inputs"]["replays_sha256"], test
        seen.add(test)
    assert seen == set(field.PRIOR) and len(seen) == 23
    print("Verified 23 archived pairings, 2300 games", sorted(seen), flush=True)


def publish(trial, stockfish, check):
    result = trial["results"]
    test = result["id"]
    assert result["dev"] == field.DEV and result["base"] in field.SCHEDULE
    assert test not in field.PRIOR and trial["config"]["dev_mode"] == field.MODE
    if not check and not (audit.JUDGE / f"{test}.verified").exists():
        with audit.judge_slot():
            audit.four_judge.one(test, 2)
    scored, proof = validate(trial, audit.JUDGE, stockfish)
    data = audit.summaries(trial, scored)
    stamp = audit.PILOTS / f"larger-benchmark-field-{test}.verified"
    summary = stamp.with_suffix(".json")
    for other in audit.PILOTS.glob("*.verified"):
        path = other.with_suffix(".json")
        if path != summary and path.is_file():
            assert audit.read(path)["id"] != test, f"Duplicate #{test} in {path}"
    if not check and not summary.exists():
        audit.write(summary, json.dumps(data, allow_nan=False, separators=(",", ":")).encode())
    assert audit.read(summary) == data
    if not check and not stamp.exists():
        audit.write(stamp, proof)
    assert stamp.read_bytes() == proof
    print(time.ctime(), "Verified", test, result["base"], "ACPL",
          scored["dev"]["acpl"], scored["base"]["acpl"], flush=True)


def main():
    if not __debug__:
        raise RuntimeError("Assertions are required for audit validation")
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--check", action="store_true")
    cli.add_argument("--final", action="store_true")
    args = cli.parse_args()
    stockfish = audit.acpl.hash_file(audit.acpl.STOCKFISH)
    historical(stockfish)
    done = {}
    while True:
        try:
            matches = list(field.completed())
            ids = {t["results"]["id"] for t in matches}
            assert done.keys() <= ids and len(ids) == len(matches) <= len(field.SCHEDULE)
            for trial in matches:
                test = trial["results"]["id"]
                if test in done:
                    assert trial["results"] == done[test]
                    continue
                publish(trial, stockfish, args.check)
                done[test] = trial["results"]
                print(f"Audited and judged {23 + len(done)}/27", flush=True)
            if len(done) == len(field.SCHEDULE) or not args.watch:
                if args.final and len(done) != len(field.SCHEDULE):
                    cli.error(f"Only {len(done)}/4 new matches complete")
                return
        except (PermissionError, json.JSONDecodeError) as exc:
            if not args.watch:
                raise
            print("Retrying after concurrent file update", exc, flush=True)
        time.sleep(8)


if __name__ == "__main__":
    main()
