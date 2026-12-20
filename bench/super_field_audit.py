"""Audit completed field legs, including preserved historical games.

Run with --watch while super_field.py plays. Add --lewm for lewm_field.py
or --blind for super_blind_field.py. Use --policies for policy_field.py or
--benchmark for super_benchmark_field.py. Use --classical for classical_field.py.
Each watcher publishes the inputs to pilot_replays.py after each leg. --check
revalidates the completed legs, including the audit, judge and replay hashes,
without writing or starting engines. Add --final to require all scheduled legs.
"""
import argparse
from contextlib import contextmanager
import errno
from hashlib import sha256
import json
import os
from statistics import mean
import sys
import time

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"

import acpl
import four_judge
from four_replays import write

ROOT = four_judge.ROOT
JUDGE = four_judge.OUT
PILOTS = ROOT / "runs/super384"
ORIGINAL = 552
BLIND = "Super Blind JEPAfish"
BLIND_ORIGINALS = {669: "super-blind-blind-time", 672: "super-blind-super-time"}
BENCHMARK = "Super Benchmark NNUE"
BENCHMARK_ORIGINALS = {573: "superbench"}
CLASSICAL = "Classical Benchmark"
SUPPLEMENTS = {307, 308}
LEWM = "LeWM-Chess"
SIDES = ("dev", "base")
FIELDS = ("depth", "nodes", "predictions", "attempts", "retries", "candidates")


def read(path):
    return json.loads(path.read_bytes())


@contextmanager
def judge_slot(policies=False):
    """Share one pair of workers across the searchers and one across the policies."""
    lock = ".policy-audit.lock" if policies else ".field-audit.lock"
    with (JUDGE / lock).open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            while True:
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    time.sleep(.5)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield


def summaries(trial, scored):
    """Collect the same report fields as search384_matches, including external UCI opponents."""
    r, cfg = trial["results"], trial["config"]
    test = r["id"]
    replay_hash = sha256()
    stats = [[], []]
    assert len(scored["records"]) == 100
    for game, record in enumerate(scored["records"], 1):
        assert (record["game"], record["opening"]) == (game, trial["openings"][(game - 1) // 2])
        raw = acpl.replay_path(test, game).read_bytes()
        replay_hash.update(sha256(raw).hexdigest().encode())
        item = json.loads(raw)
        assert (item["testId"], item["gameNumber"]) == (test, game)
        for ply, frame in enumerate(item["frames"][:-1]):
            entry = frame["engines"][ply % 2]
            if not entry:
                continue
            idx = (ply + game - 1) % 2
            assert entry["ply"] == ply and entry["mode"] == cfg[SIDES[idx] + "_mode"]
            if entry["mode"] == "super":
                assert entry["predictions"] == 1 and entry["horizon"] == 4
            if entry["mode"] == "fixed":
                assert entry["predictions"] == 0 and entry["windowCp"] == 40
                assert entry.get("horizon") is None
            stats[idx].append(entry)
    assert replay_hash.hexdigest() == scored["inputs"]["replays_sha256"]
    data = dict(r, scorePct=r["wins"] + .5 * r["draws"])
    for side, entries in zip(SIDES, stats):
        assert entries
        wall = sum(p[side + "_wall_ns"] for p in trial["pairs"])
        summary = dict(moves=len(entries), ms=round(wall / 1e6 / len(entries), 5))
        for field in FIELDS:
            if all(isinstance(e.get(field), (int, float)) for e in entries):
                summary[field] = round(mean(e[field] for e in entries), 4)
        data[side + "Stats"] = summary
    return data


def publish(trial, sf_hash, check, lewm, blind=False, policies=False, benchmark=False, classical=False):
    r = trial["results"]
    test = r["id"]
    if classical:
        cfg = trial["config"]
        assert r["dev"] == CLASSICAL
        assert cfg["dev_mode"] == "external" and cfg["dev_engine"] == "classical384.exe"
        assert not cfg.get("dev_model") and not cfg["dev_option"]
        assert not any(k.startswith("dev_") for k in trial["sha256"])
    elif benchmark:
        side = "base" if test in BENCHMARK_ORIGINALS else "dev"
        assert r[side] == BENCHMARK
        assert trial["config"][side + "_mode"] == "fixed"
        assert side + "_pred" not in trial["sha256"]
    elif policies:
        from policy_field import PRIOR
        assert trial["config"]["dev_mode"] == {"Searchless JEPAfish":"greedy","Oracle JEPAfish":"multioracle"}[r["dev"]]
    elif lewm:
        assert r["base" if test in SUPPLEMENTS else "dev"] == LEWM
    else:
        assert r["dev"] == (BLIND if blind else "Super JEPAfish") and trial["config"]["dev_mode"] == "super"
    assert r["tc"] == "MT=20"
    assert r["games"] == r["wins"] + r["draws"] + r["losses"] == 100 and not r["error"]
    if not check:
        # Uses bench/audit.py, then bench/acpl.py --nodes 12000 --jobs 2.
        # The judge resumes any checkpoint and never launches a game.
        if not (JUDGE / f"{test}.verified").exists():
            with judge_slot(policies):
                four_judge.one(test, 2)
    proof = (JUDGE / f"{test}.verified").read_bytes()
    assert proof.startswith(f"#{test} verified 100 legal games, 50 paired starts,".encode())
    scored = read(JUDGE / f"{test}.json")
    assert scored["complete"] and scored["test_id"] == test and scored["games"] == 100
    inputs = scored["inputs"]
    assert inputs["match_sha256"] == acpl.hash_file(ROOT / f"runs/match-{test}.json")
    method = inputs["method"]
    assert method["judge"] == "Stockfish 19" and method["judge_sha256"] == sf_hash
    assert method["options"] == acpl.OPTIONS and method["nodes"] == 12000 and method["cap_cp"] == 1000
    for side in SIDES:
        assert scored[side] == acpl.metrics(scored["records"], side, r[side])
    data = summaries(trial, scored)
    print(time.ctime(), "Verified", test, r["dev"], "vs", r["base"], "ACPL",
          scored["dev"]["acpl"], scored["base"]["acpl"], flush=True)
    if test in SUPPLEMENTS:
        # These replays are already published with the supplemental games.
        return

    # Keep the previously published name and files for the original match.
    prefix = "policy" if policies else "lewm" if lewm else "super-blind" if blind else "super"
    stem = "super-tuned-time" if test == ORIGINAL else f"{prefix}-field-{test}"
    if blind:
        stem = BLIND_ORIGINALS.get(test, stem)
    if policies:
        stem = PRIOR.get(test, stem)
    if benchmark:
        stem = BENCHMARK_ORIGINALS.get(test, f"super-benchmark-field-{test}")
    if classical:
        stem = f"classical-field-{test}"
    marker = PILOTS / (stem + ".verified")
    summary = marker.with_suffix(".json")
    for stamp in PILOTS.glob("*.verified"):
        other = stamp.with_suffix(".json")
        if other != summary and other.exists():
            assert read(other)["id"] != test, f"Already published #{test} at {other}"
    if blind and test in BLIND_ORIGINALS:
        # These two trials additionally recorded NPS and the full window
        # histogram. Retain both and compare every common statistic.
        prior = read(summary)
        for side in SIDES:
            key = side + "Stats"
            for field in ("nps", "windowCpCounts"):
                prior[key].pop(field)
        assert prior == data, summary
        assert marker.read_bytes().strip() == proof.strip(), marker
        return
    if not check and test != ORIGINAL and not (policies and test in PRIOR) and test not in BENCHMARK_ORIGINALS:
        if not summary.exists():
            write(summary, json.dumps(data, allow_nan=False, separators=(",", ":")).encode())
        assert read(summary) == data
        if not marker.exists():
            write(marker, proof)
    assert read(summary) == data, summary
    assert marker.read_bytes().strip() == proof.strip(), marker


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization to enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--final", action="store_true")
    field = parser.add_mutually_exclusive_group()
    field.add_argument("--lewm", action="store_true")
    field.add_argument("--blind", action="store_true")
    field.add_argument("--policies", action="store_true")
    field.add_argument("--benchmark", action="store_true")
    field.add_argument("--classical", action="store_true")
    args = parser.parse_args()
    if args.classical:
        import classical_field
        assert classical_field.DEV == CLASSICAL and not classical_field.PRIOR
        completed = classical_field.completed
        label, total, expected = CLASSICAL, len(classical_field.SCHEDULE), set()
    elif args.benchmark:
        from super_benchmark_field import completed, SCHEDULE, PRIOR, SUPER_BENCHMARK
        assert SUPER_BENCHMARK == BENCHMARK and PRIOR == BENCHMARK_ORIGINALS
        expected = set(PRIOR)
        label, total = BENCHMARK, len(SCHEDULE) + len(expected)
    elif args.policies:
        from policy_field import completed, PRIOR
        label, total, expected = "Searchless and Oracle", 47, set(PRIOR)
    elif args.blind:
        from super_blind_field import completed
        label, total, expected = BLIND, 24, set(BLIND_ORIGINALS)
    elif args.lewm:
        from lewm_field import completed
        label, total, expected = LEWM, 23, SUPPLEMENTS
    else:
        from super_field import completed
        label, total, expected = "Super JEPAfish", 23, {ORIGINAL}

    if not args.check:
        JUDGE.mkdir(exist_ok=True, parents=True)
        PILOTS.mkdir(exist_ok=True, parents=True)
    if args.watch:
        sys.stderr = sys.stdout
    sf_hash = acpl.hash_file(acpl.STOCKFISH)
    done = {}
    occupied = four_judge.finished()
    print(time.ctime(), label, "field", "read-only" if args.check else "Stockfish 19, 12k nodes, 2 workers", flush=True)
    while True:
        try:
            trials = list(completed())
            ids = {t["results"]["id"] for t in trials}
            opponents = {frozenset(t["results"][s] for s in SIDES) for t in trials}
            assert expected <= ids and not ids.intersection(occupied)
            assert len(trials) == len(ids) == len(opponents) <= total
            assert done.keys() <= ids
            for trial in trials:
                test = trial["results"]["id"]
                if test in done:
                    assert done[test] == trial["results"]
                    continue
                publish(trial, sf_hash, args.check, args.lewm, args.blind, args.policies,
                        args.benchmark, args.classical)
                done[test] = trial["results"]
                print(f"Audited and judged {len(done)}/{total}", flush=True)
            if len(done) == total or not args.watch:
                if args.final and len(done) != total:
                    parser.error(f"Only {len(done)} of {total} field legs complete")
                return
        except (PermissionError, json.JSONDecodeError) as error:
            if not args.watch:
                raise
            print("Retrying after concurrent write", error, flush=True)
        time.sleep(8)


if __name__ == "__main__":
    main()
