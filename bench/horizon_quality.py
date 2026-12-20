"""Compare five horizon/search settings against cold, unrestricted Stockfish 19."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
import os
from pathlib import Path
from queue import SimpleQueue
from time import perf_counter_ns, monotonic, sleep

import chess
import chess.engine
import numpy as np

from acpl import CAP, OPTIONS, ROOT, STOCKFISH, evaluate, hash_file
from speed import start, send, read

SOURCE = ROOT/"bench/move_quality.json"
EXE = ROOT/"engine/jepa-horizon.exe"
MODEL = ROOT/"models/horizon/cnn712.nnue"
CAL_EXE = ROOT/"engine/jepa-712.exe"
CAL_MODEL = ROOT/"models/scale/medium-free.nnue"
OUT = ROOT/"runs/horizon/quality.json"
JUDGE_NODES = 60000
BASE_NODES = 45000
DEEP_NODES = 60000
CONDITIONS = {
    "tuned": ("tuned",BASE_NODES),
    "six": ("six",BASE_NODES),
    "policy": ("policy",BASE_NODES),
    "tuned_deep": ("tuned",DEEP_NODES),
    "policy_deep": ("policy",DEEP_NODES),
}
SIDECAR = MODEL.with_suffix(".nnue.policy")
SEED = 1303
BOOT = 5000
COUNT = 500


def positions():
    raw = json.loads(SOURCE.read_bytes())["boards"]
    # Never reuse a source game from the first 500 policy-lab boards.
    seen = {r["source"] for r in raw[:500]}
    rows = []
    for i,r in enumerate(raw[500:],500):
        if r["source"] in seen:
            continue
        seen.add(r["source"])
        rows.append(dict(index=i, source=r["source"], fen=r["fen"], ply=r["ply"]))
    assert len(rows) >= COUNT+80 and len({r["fen"] for r in rows}) == len(rows)
    return rows[:COUNT], rows[-80:]


def search(proc, board, mode, budget):
    send(proc, "ucinewgame")
    send(proc, "position fen "+board.fen())
    send(proc, "isready")
    if read(proc) != "readyok":
        raise RuntimeError("Engine not ready")
    fields = meta = None
    began = perf_counter_ns()
    send(proc, f"go nodes {budget}")
    while True:
        line = read(proc)
        if line.startswith("bestmove "):
            wall = perf_counter_ns()-began
            move = line.split()[1]
            break
        if line.startswith("info depth "):
            fields = line.split()
        if line.startswith("info string jepa "):
            meta = json.loads(line.removeprefix("info string jepa "))
    if not fields or not meta or meta["mode"] != mode or chess.Move.from_uci(move) not in board.legal_moves:
        raise RuntimeError(f"Bad reading for {mode} at {board.fen()}")
    stats = {k:int(fields[fields.index(k)+1]) for k in ("depth","nodes","time")}
    if mode != "tuned":
        assert meta["policyHorizon"] == {"policy":6.5,"six":6}[mode]
        assert meta["policyCalls"] >= 0 and meta["policyMoves"] >= 0
    else:
        assert meta.get("policyCalls",0) == meta.get("policyMoves",0) == 0
    return dict(move=move,depth=stats["depth"],nodes=stats["nodes"],uci_ms=stats["time"],
                wall_ms=wall/1e6,calls=meta.get("policyCalls",0),scored_moves=meta.get("policyMoves",0),
                root_policy="policyFrom" in meta)


def calibrate():
    boards = [chess.Board(r["fen"]) for r in positions()[1]]
    with ExitStack() as stack:
        player = start(stack, CAL_EXE, CAL_MODEL, "tuned", 16)
        for budget in (8000,39000,45000,52000,60000,68000):
            sample = [search(player, b, "tuned", budget) for b in boards]
            print(budget, {k:round(float(np.mean([x[k] for x in sample])),4)
                           for k in ("depth","nodes","uci_ms","wall_ms")}, flush=True)


def one(worker, row, number, reference):
    players, judge = worker
    board = chess.Board(row["fen"])
    assert board.is_valid() and board.ply()==row["ply"] and not board.is_game_over()
    # Rotate which setting is searched first. Hash and game history are reset every time.
    names = list(CONDITIONS)
    offset = number % len(names)
    readings = {}
    for label in names[offset:] + names[:offset]:
        mode, budget = CONDITIONS[label]
        readings[label] = search(players[mode], board, mode, budget)
    best, forced_best = reference
    moves = {a["move"] for a in readings.values()}
    # Force the reference too for an equal-root-budget sensitivity analysis.
    forced = {best["move"]:forced_best}
    for m in sorted(moves - forced.keys()):
        forced[m] = evaluate(judge,board,JUDGE_NODES,chess.Move.from_uci(m))
    for a in readings.values():
        move = a["move"]
        a["match"] = move == best["move"]
        a["forced_cp"] = forced[move]["cp"]
        # Identical to bench/acpl.py. Cold root constraints can improve the played
        # move's score, so force a match to zero and floor other losses at zero.
        a["loss_cp"] = 0 if a["match"] else max(0,min(CAP,best["cp"]-a["forced_cp"]))
        a["forced_loss_cp"] = max(0,min(CAP,forced[best["move"]]["cp"]-a["forced_cp"]))
    return dict(**row, best=best, judge=forced, players={k:readings[k] for k in names})


def statistics(rows):
    # One position per source game. Use the same whole-game draws for all paired
    # differences. No game outcomes, ratings or WDL transformations enter this test.
    n = len(rows)
    assert n == len({r["source"] for r in rows}) == COUNT
    draws = np.random.default_rng(SEED).integers(n,size=(BOOT,n))
    def interval(v):
        samples = v[draws].mean(axis=1)
        return np.quantile(samples,[.025,.975]).round(5).tolist()

    means, diffs = {}, []
    arrays = {}
    for name,(mode,budget) in CONDITIONS.items():
        data = [r["players"][name] for r in rows]
        values = arrays[name] = {k:np.asarray([a[k] for a in data]) for k in data[0]}
        assert (values["calls"].sum()>0) == (mode!="tuned")
        metrics = dict(mode=mode,budget=budget,match_count=int(values["match"].sum()),
                       active_count=int((values["calls"]>0).sum()),root_count=int(values["root_policy"].sum()))
        for label, key in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),("mean_depth","depth"),
                           ("mean_nodes","nodes"),("mean_wall_ms","wall_ms"),("mean_uci_ms","uci_ms"),
                           ("mean_calls","calls"),("mean_scored_moves","scored_moves")):
            metrics[label] = round(float(values[key].mean()),5)
            metrics[label+"_95"] = interval(values[key])
        metrics["active_pct"] = 100*metrics["active_count"]/n
        metrics["match_pct"] = 100*metrics["match_count"]/n
        means[name] = metrics
    for left,right in combinations(CONDITIONS,2):
        a,b = arrays[left], arrays[right]
        changed = a["move"] != b["move"]
        d = a["loss_cp"]-b["loss_cp"]
        forced = b["forced_cp"]-a["forced_cp"]
        assert not d[~changed].any() and not forced[~changed].any()
        diffs.append(dict(earlier=left,later=right,changed=int(changed.sum()),
                          acpl_saved=round(float(d.mean()),5),acpl_saved_95=interval(d),
                          forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=interval(forced),
                          forced_better_10cp=int((forced>=10).sum()),forced_worse_10cp=int((forced<=-10).sum())))
    return means, diffs


def run(jobs, wait):
    if not 1 <= jobs <= 6:
        raise ValueError("Select 1 to 6 workers")
    boards, calibration = positions()
    early = {p:hash_file(p) for p in (SOURCE,STOCKFISH,Path(__file__),ROOT/"bench/acpl.py")}
    files = (SOURCE, Path(__file__),ROOT/"bench/acpl.py",ROOT/"bench/speed.py",
             CAL_EXE,CAL_MODEL,EXE,MODEL,SIDECAR,STOCKFISH)
    def fingerprints():
        return {p.relative_to(ROOT).as_posix():hash_file(p) for p in files}
    ready = SimpleQueue()
    began = monotonic()
    rows = []
    with ExitStack() as stack:
        for _ in range(jobs):
            sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"] == "Stockfish 19"
            sf.configure(OPTIONS)
            ready.put(sf)

        def reference(row):
            board = chess.Board(row["fen"])
            judge = ready.get()
            try:
                best = evaluate(judge, board, JUDGE_NODES)
                return best, evaluate(judge,board,JUDGE_NODES,chess.Move.from_uci(best["move"]))
            finally:
                ready.put(judge)

        with ThreadPoolExecutor(jobs) as pool:
            references = list(pool.map(reference,boards))
        print("Scored",len(references),"Stockfish references in",round(monotonic()-began,1),"s",flush=True)
        deadline = monotonic()+wait
        while wait and (not SIDECAR.exists() or SIDECAR.stat().st_size != 8+4*(273881+2*53952)):
            if monotonic()>deadline:
                raise TimeoutError("Waiting for horizon policy export")
            sleep(2)
        assert MODEL.read_bytes() == CAL_MODEL.read_bytes()
        assert all(hash_file(p)==v for p,v in early.items())
        hashes = fingerprints()
        for _ in range(jobs):
            players = {m:start(stack,EXE,MODEL,m,16) for m in ("tuned","six","policy")}
            ready.put((players,ready.get()))

        def process(item):
            number,row = item
            worker = ready.get()
            try:
                return one(worker,row,number,references[number])
            finally:
                ready.put(worker)

        with ThreadPoolExecutor(jobs) as pool:
            for row in pool.map(process,enumerate(boards)):
                rows.append(row)
                if len(rows)%50==0:
                    print(len(rows),"/",COUNT,round(monotonic()-began,1),"s",flush=True)
    assert hashes == fingerprints()
    means, diffs = statistics(rows)
    record = dict(sha256=hashes,positions=COUNT,source_games=COUNT,jobs=jobs,threads_per_engine=1,
                  sample="First unseen source games after row 500 of bench/move_quality.json, excluding all first-500 sources. FEN only.",
                  calibration=dict(indices=[r["index"] for r in calibration],mode="tuned",engine=CAL_EXE.name,
                                   model=CAL_MODEL.name,mean_depth={"45000":6.55,"60000":6.925}),
                  player_hash_mb=16,judge="Stockfish 19",judge_options=OPTIONS,judge_nodes=JUDGE_NODES,
                  judge_searches=sum(1+len(r["judge"]) for r in rows), cap=CAP,
                  bootstrap=dict(unit="source game",seed=SEED,draws=BOOT,level=.95,method="paired percentile"),
                  method="Cold searches. ACPL follows bench/acpl.py. Unrestricted best minus forced player score, "
                         "zero on match, scores clipped to +/-1000 and losses clipped to [0,1000]. "
                         "Forced ACPL also scores the reference as a forced move. Positive acpl_saved means "
                         "less loss for later. Positive forced_cp_gain means a higher forced-move evaluation for later. "
                         "Wall time runs from go to bestmove. UCI time is elapsed search time.",
                  means=means,summary=diffs,boards=rows)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(record,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    os.replace(tmp,OUT)
    for name,m in means.items():
        print(name, {k:m[k] for k in ("acpl","acpl_95","mean_depth","mean_nodes","mean_wall_ms","mean_calls")})
    for d in diffs:
        print(d["earlier"],d["later"],d["changed"],"ACPL saved",d["acpl_saved"],d["acpl_saved_95"],
              "forced gain",d["forced_cp_gain"],d["forced_cp_gain_95"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs",type=int,default=6)
    parser.add_argument("--calibrate",action="store_true")
    parser.add_argument("--wait",type=int,default=0,help="After scoring references, wait up to N seconds for policy export")
    args = parser.parse_args()
    if args.calibrate:
        calibrate()
    else:
        run(args.jobs, args.wait)
