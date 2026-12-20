"""Compare raw delta policy cost and complete UCI depth-6 searches on matched starts."""
from contextlib import ExitStack
import argparse
from pathlib import Path
import json
import os
import platform
import statistics as stats
import subprocess
from tempfile import TemporaryDirectory
import time

import chess
from speed import ROOT, digest, openings, start, send, read

ENGINE = ROOT / "engine/jepa-delta.exe"
MODEL = ROOT / "models/scale/delta6.nnue"
POLICY = Path(str(MODEL) + ".policy")
BOOK = ROOT / "bench/combined.txt"
OUT = ROOT / "runs/scale/cost.json"
ZIG = ROOT / "engine/.compiler/ziglang/zig.exe"
CPP = ROOT / "bench/delta_cost.cpp"
FLAGS = ("-std=c++17", "-O3", "-DNDEBUG", "-march=haswell", "-ffp-contract=fast",
         "-fno-math-errno", "-fno-trapping-math", "-DJEPA_DELTA", "-DJEPA_SELECTIVE",
         "-DJEPA_POLICY", "-DJEPA_FOCUS", "-s")
SEED, DEPTH, HASH, ROUNDS = 7316, 6, 16, 2
ITERATIONS, BATCHES = 250, 31


def distribution(values):
    deciles = stats.quantiles(values, n=10, method="inclusive")
    return dict(mean=stats.mean(values), median=stats.median(values), p10=deciles[0],
                p90=deciles[-1], minimum=min(values), maximum=max(values))


def microbenchmark(starts):
    with TemporaryDirectory(prefix="jepa-cost-") as folder:
        binary = Path(folder)/"timings.exe"
        subprocess.run([ZIG, "c++", *FLAGS, CPP, "-o", binary], cwd=folder, check=True, timeout=100)
        fens = "".join(b.fen()+"\n" for _, b in starts)
        result = subprocess.run([binary, MODEL, str(ITERATIONS), str(BATCHES)], input=fens, text=True,
                                capture_output=True, check=True, timeout=30)
    lines = result.stdout.splitlines()
    scores = [[float(t) for t in line.split()[1:]] for line in lines if line.startswith("logits ")]
    batch_ns = [int(line.split()[1]) for line in lines if line.startswith("ns ")]
    assert len(batch_ns) == BATCHES and len(scores) == len(starts) and all(len(x)==128 for x in scores)
    calls = len(starts)*ITERATIONS
    nanos = distribution([elapsed/calls for elapsed in batch_ns])
    return scores, dict(shape=[512,32,8,128], floats=POLICY.stat().st_size//4,
                        matrix_macs=512*32+32*8+8*128,
                        warmup_batches=3, batches=BATCHES, calls_per_batch=calls,
                        timed_calls=BATCHES*calls, ns_per_call=nanos, batch_ns=batch_ns,
                        median_calls_per_s=1e9/nanos["median"],
                        scope="Native Policy.apply, warm weights and precomputed root embeddings. Single-position calls, compiler memory barrier on all 128 outputs. No embedding, search, move scoring or UCI in the timed loop.")


def run(proc, board, mode, logits):
    send(proc, "ucinewgame")
    send(proc, "position startpos moves "+" ".join(m.uci() for m in board.move_stack))
    send(proc, "isready")
    assert read(proc) == "readyok"
    status = telemetry = None
    begin = time.perf_counter_ns()
    send(proc, f"go depth {DEPTH}")
    while True:
        line = read(proc)
        if line.startswith("bestmove "):
            elapsed = time.perf_counter_ns()-begin
            break
        if line.startswith("info depth "):
            status = line
        if line.startswith("info string jepa "):
            telemetry = line[17:]
    words = status.split()
    meta = json.loads(telemetry)
    assert meta["mode"] == mode
    best = chess.Move.from_uci(line.split()[1])
    assert best in board.legal_moves
    if mode=="tuned":
        assert meta["policyCalls"]==0
    elif not board.is_check():
        flip = 0 if board.turn else 56
        assert meta["policyCalls"] > 0
        assert abs(meta["policyFrom"] - logits[best.from_square ^ flip]) < .001
        assert abs(meta["policyTo"] - logits[64+(best.to_square ^ flip)]) < .001
    get = lambda key: int(words[words.index(key)+1])
    score = words.index("score")+1
    assert get("depth")==DEPTH or words[score]=="mate"
    return dict(depth=get("depth"), seldepth=get("seldepth"), nodes=get("nodes"),
                reported_nps=get("nps"), uci_ms=get("time"), wall_ms=elapsed/1e6,
                calls=meta["policyCalls"], scored_moves=meta["policyMoves"],
                bestmove=best.uci(), san=board.san(best), score=" ".join(words[score:score+2]))


def summarize(rows, mode):
    entries = [row[mode] for row in rows]
    fields = ("nodes", "depth", "seldepth", "calls", "scored_moves", "uci_ms", "wall_ms")
    result = {k:distribution([entry[k] for entry in entries]) for k in fields}
    nodes = sum(entry["nodes"] for entry in entries)
    for source in ("uci", "wall"):
        total = sum(entry[source+"_ms"] for entry in entries)
        result[source+"_aggregate_nps"] = 1000*nodes/total
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--quiet",action="store_true",help="Use after all concurrent matches and audits have stopped.")
    args=cli.parse_args()
    assert POLICY.stat().st_size == 17832*4
    starts = openings(BOOK,30,SEED)
    assert len({b.fen() for _, b in starts}) == 30
    logits, micro = microbenchmark(starts)
    print("Raw policy ns", micro["ns_per_call"], flush=True)
    modes = ("tuned", "policy")
    results = []
    with ExitStack() as stack:
        engines = {mode:start(stack, ENGINE, MODEL, mode, HASH) for mode in modes}
        for mode in modes:
            run(engines[mode], starts[0][1], mode, logits[0])
        for turn in range(ROUNDS):
            for index, (key, board) in enumerate(starts):
                order = modes if (index+turn)%2==0 else modes[::-1]
                sample = dict(opening=key, fen=board.fen(), trial=turn+1, first=order[0])
                for mode in order:
                    sample[mode] = run(engines[mode], board, mode, logits[index])
                if turn:
                    for mode in modes:
                        for field in ("nodes","bestmove","depth","score","calls"):
                            assert sample[mode][field]==results[index][mode][field], (index, mode, field)
                results.append(sample)
    summary = {mode:summarize(results,mode) for mode in modes}
    base, test = (summary[m] for m in modes)
    raw_ns = micro["ns_per_call"]["median"]
    relative = dict(
        changed_bestmoves=sum(row["tuned"]["bestmove"]!=row["policy"]["bestmove"] for row in results[:30]),
        node_ratio=test["nodes"]["mean"]/base["nodes"]["mean"],
        uci_time_ratio=test["uci_ms"]["mean"]/base["uci_ms"]["mean"],
        wall_time_ratio=test["wall_ms"]["mean"]/base["wall_ms"]["mean"],
        paired_wall_ratio=distribution([row["policy"]["wall_ms"]/row["tuned"]["wall_ms"] for row in results]),
        tuned_mean_uci_ms_over_one_warm_policy_call=1e6*base["uci_ms"]["mean"]/raw_ns,
        estimated_mean_policy_kernel_ms=test["calls"]["mean"]*raw_ns/1e6,
        estimated_policy_kernel_fraction=test["calls"]["mean"]*raw_ns/(1e6*test["uci_ms"]["mean"]))
    headers = [ROOT/"engine"/name for name in ("policy.hpp","nnue.hpp","search.hpp")]
    provenance = {str(p.relative_to(ROOT)):digest(p) for p in [ENGINE, MODEL, POLICY, BOOK, CPP, *headers]}
    report = dict(cpu=platform.processor(), system=platform.platform(), logical_cpus=os.cpu_count(),
                  compiler_flags=FLAGS, sha256=provenance, depth=DEPTH, hash_mb=HASH, threads=1,
                  positions=len(starts), repeats=ROUNDS, sample_seed=SEED,
                  method="30 distinct starts stratified by first two opening plies. Two sequential counterbalanced trials per position. One warm-up search per mode. Clear hash, killers and history before each trial. UCI time is engine-reported integer milliseconds. Wall time runs from go to bestmove, excluding startup, position setup and clearing.",
                  caveat="Shared host with concurrent 12-job OpenBench testing. Scheduling and cache competition affect times. Warm isolated kernel time times calls is an estimate, not a profile of the engine. Ordering can change the searched tree. A policy call ranks moves and does not replace depth-six search.",
                  microbenchmark=micro, summary=summary, comparison=relative, trials=results)
    if args.quiet:
        report["caveat"]=report["caveat"].replace("Shared host with concurrent 12-job OpenBench testing.",
                                                  "Same host, after local match workload and audits finished.")
    out=OUT.with_name("cost-quiet.json") if args.quiet else OUT
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(summary,relative)


if __name__=="__main__":
    main()
