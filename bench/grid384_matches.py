"""OpenBench comparison of two 48k grid CNNs and their incremental controls.

Run .venv/Scripts/python.exe -B -u bench/grid384_matches.py for all four legs
or append individual case names, e.g. named-time named-nodes. A rerun reuses
completed legs and audits. --check verifies the saved results and replay hashes
offline. --status displays progress without playing games. If a worker stopped
partway through a leg, --retry-interrupted starts a new test for that leg and
retains the first attempt. Only complete 100-game legs enter the comparison.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from dozen_ratings import ROOT, REPS, SEED, direct, draws, points, triple
from compile_championship import telemetry
from expanded import read_manifest
from openbench_local import digest
from run import RUNS, options, schedule, snapshot

OUT = RUNS / "grid384"
RESULTS = OUT / "results.json"
CASES = ("named-time", "blind-time", "named-nodes", "blind-nodes")
BOOK = ROOT / "bench/final50.txt"
GRID = ROOT / "engine/jepa-grid384.exe"
SPARSE = ROOT / "engine/jepa-384.exe"


def settings(case):
    arm, limit = case.split("-")
    grid = ROOT / f"models/grid384/{arm}.jpc"
    sparse = ROOT / "models/named" / ("dozen384.nnue" if arm == "named" else "unlabeled384.nnue")
    args = ["--book", str(BOOK), "--seed", "701", "--games", "100", "--hash", "16", "--jobs", "3",
            "--no-feed", "--no-adjudication", "--max-plies", "300"]
    args += ["--movetime", "26"] if limit == "time" else ["--nodes", "1600"]
    # Register both through their actual UCI options. The blind models have
    # disabled concept reports, so the external path omits inert placeholders.
    for side, label, exe, key, net, mode in (
        ("dev", "Grid CNN", GRID, "EvalFile", grid, "blended"),
        ("base", "Incremental", SPARSE, "Model", sparse, "tuned"),
    ):
        flag = "--" + side + "-"
        args.extend([flag+"label", f"{label} 384 {arm} (48k)", flag+"engine", str(exe),
                     flag+"option", f"{key}=../{net.relative_to(ROOT).as_posix()}", flag+"option", f"Mode={mode}"])
    return args, grid, sparse


def inputs(case):
    args, grid, sparse = settings(case)
    meta, ref = [read_manifest(net.with_suffix(".json")) for net in (grid, sparse)]
    for key in ("seed", "batch", "epochs", "training_positions", "validation_positions",
                "horizon", "mask_fraction", "temporal_weight", "training_only_predictor_parameters"):
        assert meta[key] == ref[key], key
    named = case.startswith("named-")
    for net, m in ((grid, meta), (sparse, ref)):
        assert m["training_games"] == 48000 and m["validation_games"] == 2000
        assert m["trainable_evaluator_parameters"] == 148033 and m["evaluator_parameters"] == 151113
        assert m["explicit_per_side"] == (12 if named else 0) and m["sha256"] == digest(net)
    assert meta["mode"] == "blended" and meta["training_mode"] == "jepa"
    assert meta["concept_supervision"] is named and meta["concept_outputs_valid"] is named
    assert meta["latent_width"] == 384 and ref["width_per_side"] == 192
    assert grid.read_bytes()[:8] == b"JPG38401" and grid.stat().st_size == 604460
    assert sparse.stat().st_size == 604452
    assert not any(Path(str(sparse) + ext).exists() for ext in (".pred", ".policy", ".boost", ".add"))
    return args, dict(book=digest(BOOK), dev=digest(GRID), dev_EvalFile=digest(grid),
                      base=digest(SPARSE), base_Model=digest(sparse))


def discover():
    """Recover completed tests even if the coordinator lost its final log line."""
    targets = {}
    for case in CASES:
        a = options(settings(case)[0])
        targets[a.dev_label, a.base_label, a.tc] = case
    done, unfinished = {}, {}
    for path in RUNS.glob("match-*.json"):
        m = read_manifest(path)
        c, r = m["config"], m.get("results")
        case = targets.get((c["dev_label"], c["base_label"], c["tc"]))
        if not case:
            continue
        if not r or r["error"] or r["games"] != 100:
            unfinished.setdefault(case, []).append(path.stem)
            continue
        if case in done:
            raise ValueError(f"Duplicate completed tests for {case}")
        assert path.stem == f"match-{r['id']}"
        done[case] = m
    return done, unfinished


def validate(case, m):
    args, hashes = inputs(case)
    a = options(args)
    c, r = m["config"], m["results"]
    assert m["sha256"] == hashes and not r["error"] and r["games"] == c["games"] == 100
    assert c["tc"] == r["tc"] == c["base_tc"] == a.tc
    for key in ("seed", "jobs", "hash", "max_plies", "no_adjudication", "no_feed", "nodes", "movetime"):
        assert c[key] == getattr(a, key), key
    for side in ("dev", "base"):
        assert r[side] == c[side + "_label"] == getattr(a, side + "_label")
        assert c[side + "_engine"] == getattr(a, side + "_engine").name
        assert c[side + "_mode"] == "external"
        opts = getattr(a, side + "_option")
        assert c[side + "_option"] == opts
        assert c[side + "_config"] == dict(Threads=1, Hash=16, **dict(o.split("=", 1) for o in opts))
    assert m["openings"] == [p["opening"] for p in m["pairs"]] == [name for name, _ in schedule(a)]
    assert len(set(m["openings"])) == 50 and all(len(p["dev_points"]) == 2 for p in m["pairs"])
    scores = Counter(x for p in m["pairs"] for x in p["dev_points"])
    assert [scores[1], scores[.5], scores[0]] == [r["wins"], r["draws"], r["losses"]]
    hist = Counter(int(2 * x) for x in points(m))
    assert [hist[i] for i in range(5)] == r["penta"]


def audit(m, check):
    test = m["results"]["id"]
    recorded = OUT / f"{test}.verified"
    source = digest(RUNS / f"match-{test}.json")
    replays = sha256()

    def inspect(number, raw, game):
        assert game["testId"] == test and game["gameNumber"] == number
        replays.update(sha256(raw).digest())
        for ply, frame in enumerate(game["frames"][:-1]):
            e = frame["engines"][ply % 2]
            if e and e.get("ply") == ply:
                assert e["mode"] == "external" and 0 < e["nodes"]
                if m["config"]["nodes"]:
                    assert e["nodes"] <= m["config"]["nodes"]

    with TemporaryDirectory() as folder:
        stats = telemetry(test, m, Path(folder), inspect_replay=inspect)
    signature = dict(match=source, replays=replays.hexdigest(), audit=digest(ROOT/"bench/audit.py"))
    if recorded.exists():
        proof = read_manifest(recorded)
        assert proof["sha256"] == signature and proof["message"].startswith(f"#{test} verified 100 legal games")
    elif check:
        raise ValueError(f"Missing OpenBench audit for test {test}")
    else:
        for attempt in range(4):
            process = subprocess.run([sys.executable, "-B", "bench/audit.py", str(test)],
                                     cwd=ROOT, capture_output=True, text=True)
            if not process.returncode:
                break
            if attempt == 3:
                raise RuntimeError(process.stderr or process.stdout)
            time.sleep(3)
        message = process.stdout.strip()
        assert message.startswith(f"#{test} verified 100 legal games")
        snapshot(recorded, dict(sha256=signature, message=message))
        print(message, flush=True)
    return stats, signature


def summarize(c, m, side):
    assert c["games"] == 100 and c["depthN"] == c["nodesN"] == c["moves"] > 0
    assert c["nodes"] == sum(p[side + "_nodes"] for p in m["pairs"])
    return dict(moves=c["moves"], depth=round(c["depth"]/c["moves"], 3),
                seldepth=round(c["seldepth"]/c["seldepthN"], 3) if c.get("seldepthN") else None,
                nodes=round(c["nodes"]/c["moves"], 2), nps=round(c["nodes"]*1e9/c["wallNS"]),
                ms=round(c["wallNS"]/1e6/c["moves"], 3), wallNS=c["wallNS"],
                uciMs=round(sum(p[side+"_uci_ms"] for p in m["pairs"])/c["moves"], 3),
                plies=round(c["plies"]/c["games"], 1))


def build(done, check=False):
    common, _ = draws()
    matches, scores, effects = [], {}, {}
    for case in CASES:
        if case not in done:
            continue
        m = done[case]
        validate(case, m)
        r = m["results"]
        key = r["dev"], r["base"]
        stats, signature = audit(m, check)
        row = direct({key:m}, common, key)
        scores[case] = common @ points(m)
        row.update(case=case, tc=r["tc"], penta=r["penta"], verified=True, sha256=signature,
                   devStats=summarize(stats["dev"], m, "dev"), baseStats=summarize(stats["base"], m, "base"))
        matches.append(row)
    for a, b in (("named-time", "blind-time"), ("named-nodes", "blind-nodes"),
                 ("named-nodes", "named-time"), ("blind-nodes", "blind-time")):
        if a in scores and b in scores:
            effects[a+"-minus-"+b] = triple(scores[a]-scores[b])
    return dict(final=len(matches)==4, games=100*len(matches), matches=matches, pairedDifferencesPp=effects,
                pending=[k for k in CASES if k not in done], seed=SEED, resamples=REPS,
                method="The grid CNN is dev in every leg. Each 48k evaluator has 148,033 trainable parameters. "
                       "A leg uses 50 color-reversed opening pairs, 100 games. Elo is relative to its specific "
                       "incremental opponent. Bootstrap score and percentage point differences give estimate, "
                       "lower 95% and upper 95% limits. All legs share the same opening resamples. Null Elo "
                       "indicates an unbounded estimate. Differences describe changes in the grid advantage "
                       "when both players change training or budget. No correction for multiple comparisons "
                       "or training seed variation. Depth, nodes, ms and UCI ms are means per reported move. "
                       "MS and NPS use measured wall time including engine communication.")


def play(case, retry, interrupted):
    args, _ = inputs(case)
    logs = list(OUT.glob(case+"*.log"))
    if (logs or interrupted) and not retry:
        raise RuntimeError(f"Check {case} for a running worker. If stopped, use --retry-interrupted {case}.")
    path = OUT / (case + (f"-retry{len(logs)}" if logs else "") + ".log")
    print("Playing", case, "log", path, flush=True)
    with path.open("x", encoding="utf8") as log:
        subprocess.run([sys.executable, "-B", "-u", "bench/run.py", *args], cwd=ROOT,
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    r = json.loads(path.read_text(encoding="utf8").splitlines()[-1])
    assert not r["error"] and r["games"] == 100
    m = read_manifest(RUNS / f"match-{r['id']}.json")
    assert r == m["results"]
    print(r, flush=True)
    return m


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--retry-interrupted", action="store_true")
    parser.add_argument("cases", nargs="*", metavar="CASE", help=", ".join(CASES))
    args = parser.parse_args()
    if set(args.cases) - set(CASES):
        parser.error("Valid cases are " + ", ".join(CASES))
    done, unfinished = discover()
    if args.status:
        print("Complete", {k:v["results"]["id"] for k,v in done.items()})
        print("Pending", [k for k in CASES if k not in done], "prior or live attempts", unfinished)
    elif args.check:
        assert build(done, check=True) == read_manifest(RESULTS)
        print("Verified", len(done), "completed matches")
    else:
        OUT.mkdir(exist_ok=True)
        if done:
            snapshot(RESULTS, build(done))
        for case in args.cases or CASES:
            if case not in done:
                done[case] = play(case, args.retry_interrupted, unfinished.get(case))
                snapshot(RESULTS, build(done))
        print(RESULTS)
