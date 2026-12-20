"""Compare 384 live predictions against the cached tuned 384 on the same 500 boards."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
from time import monotonic,sleep

import chess.engine
import numpy as np

from dozen_quality import (ROOT, OUT as SOURCE, BOOT, SEED, COUNT, CAP, JUDGE_NODES,
    OPTIONS, STOCKFISH, hash_file, evaluate, start, search, loss, BUDGET, NAMED)

OUT = SOURCE.with_name("live384_quality.json")
PRE = ROOT/"models/presearch384"
EXE = ROOT/"engine/jepa-order384.exe"
BASE = NAMED/"dozen384.nnue"
SHARED, THREE = PRE/"shared384.nnue", PRE/"three384.nnue"
JOBS = 2
LIVE = {"ordering": (SHARED,"ordering"), "order6": (SHARED,"order6"),
        "three": (THREE,"ordering"), "foresight": (SHARED,"foresight")}


def worker(rows,index):
    names = list(LIVE)
    with ExitStack() as stack:
        engines = {k:start(stack, EXE, net, mode, 16) for k,(net,mode) in LIVE.items()}
        sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
            str(STOCKFISH), cwd=str(STOCKFISH.parent), timeout=90))
        assert sf.id["name"] == "Stockfish 19"
        sf.configure(OPTIONS)
        for i in range(index,len(rows),JOBS):
            row = rows[i]
            board = chess.Board(row["fen"])
            players = row["players"] = {"off":row["players"]["dozen384"]}
            j = i % len(names)
            for k in names[j:]+names[:j]:
                a = players[k] = search(engines[k],board,k)
                assert a["blend_cp"] == players["off"]["blend_cp"]
            if players["ordering"]["horizon"] == 6:
                for field in ("move","depth","nodes","calls"):
                    assert players["ordering"][field] == players["order6"][field]
            for move in sorted({a["move"] for a in players.values()} - row["judge"].keys()):
                row["judge"][move] = evaluate(sf,board,JUDGE_NODES,chess.Move.from_uci(move))
            for k in names:
                players[k].update(loss(row,players[k]["move"]))
            if (i+JOBS-index) % 100 == 0:
                print("Worker",index,"through board",i+1,flush=True)


def summarize(rows):
    draws = np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    means, players, pairs = {}, {}, []
    for k in ("off",*LIVE):
        data = [r["players"][k] for r in rows]
        for row,a in zip(rows,data):
            assert all(a[f]==v for f,v in loss(row,a["move"]).items())
            assert a["nodes"] == BUDGET
        x = players[k] = {f:np.asarray([a[f] for a in data]) for f in data[0]}
        m = means[k] = dict(match_pct=round(float(x["match"].mean()*100),5))
        for label,f in (("acpl","loss_cp"), ("forced_acpl","forced_loss_cp"), ("mean_depth","depth"),
                        ("mean_nodes","nodes"), ("mean_uci_ms","uci_ms"), ("mean_wall_ms","wall_ms"),
                        ("mean_calls","calls")):
            m[label] = round(float(x[f].mean()),5)
            m[label+"_95"] = ci(x[f])
        if x["calls"].sum():
            m["mean_horizon"] = float(x["horizon"].mean())
            m["forecast_horizons"] = dict(sorted(Counter(str(h) for h in x["horizon"]).items()))
        print(k,m["acpl"],m["match_pct"],m["mean_depth"],flush=True)
    for a,b in combinations(players,2):
        x,y = players[a],players[b]
        d = x["loss_cp"]-y["loss_cp"]
        changed = x["move"]!=y["move"]
        forced = y["forced_cp"]-x["forced_cp"]
        assert not d[~changed].any() and not forced[~changed].any()
        pairs.append(dict(earlier=a,later=b,changed=int(changed.sum()),
            acpl_saved=round(float(d.mean()),5),acpl_saved_95=ci(d),
            depth_added=round(float((y["depth"]-x["depth"]).mean()),5),
            forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=ci(forced),
            forced_better_10cp=int((forced>=10).sum()),forced_worse_10cp=int((forced<=-10).sum())))
    return means, pairs


def main():
    source = json.loads(SOURCE.read_bytes())
    assert source["analysis_sha256"] == hash_file(ROOT/"bench/dozen_quality.py")
    assert all(hash_file(ROOT/k)==v for k,v in source["sha256"].items())
    assert source["judge_options"] == OPTIONS and source["cap"] == CAP
    assert source["judge_nodes"] == JUDGE_NODES == 60000 and source["budget"] == BUDGET == 16000
    assert source["bootstrap"]["seed"] == SEED and source["bootstrap"]["draws"] == BOOT
    assert source["engines"]["dozen384"] == ["engine/jepa-384.exe","models/named/dozen384.nnue","tuned"]
    rows = source["boards"]
    assert len(rows) == COUNT == 500 == len({r["source"] for r in rows})
    assert source["judge_searches"] == sum(1+len(r["judge"]) for r in rows)
    files = [SOURCE,STOCKFISH,EXE,BASE,SHARED,THREE,PRE/"training.json",ROOT/"engine/jepa-384.exe",
             ROOT/"bench/dozen_quality.py",ROOT/"bench/presearch_quality.py",ROOT/"bench/single_quality.py",
             SHARED.with_suffix(".nnue.pred"),THREE.with_suffix(".nnue.pred")]
    for _ in range(180):
        if all(p.is_file() for p in files):
            break
        sleep(1)
    assert SHARED.read_bytes() == THREE.read_bytes() == BASE.read_bytes()
    for p,n in [(SHARED,1),(THREE,3)]:
        assert p.with_suffix(".nnue.pred").stat().st_size == 49600*4*n
    rel = lambda p:p.relative_to(ROOT).as_posix()
    hashes = {rel(p):hash_file(p) for p in files}
    began = monotonic()
    with ThreadPoolExecutor(JOBS) as pool:
        list(pool.map(lambda i:worker(rows,i),range(JOBS)))
    assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
    means,pairs = summarize(rows)
    assert means["off"] == source["means"]["dozen384"]
    engines = {"off":source["engines"]["dozen384"]}
    engines.update({k:[rel(EXE),rel(net),mode] for k,(net,mode) in LIVE.items()})
    total = sum(1+len(r["judge"]) for r in rows)
    result = dict(analysis_sha256=hash_file(Path(__file__)), sha256=hashes, positions=COUNT, jobs=JOBS,
        budget=BUDGET, threads_per_engine=1, player_hash_mb=16, judge="Stockfish 19", judge_options=OPTIONS,
        judge_nodes=JUDGE_NODES, cap=CAP, bootstrap=source["bootstrap"], engines=engines,
        reused_judge_searches=source["judge_searches"], judge_searches=total,
        method=source["method"], means=means, summary=pairs, boards=rows,
        notes="off reuses the tuned dozen384 baseline from dozen_quality.json. Its time measurements "
              "are historical. The four live configurations use identical 384 evaluator weights, cold "
              "starts and rotating order. Individual paired intervals have no multiplicity correction. "
              "These positions measure move quality and do not establish Elo.")
    OUT.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print("New judge searches",total-source["judge_searches"],"elapsed",round(monotonic()-began,1))


if __name__ == "__main__":
    main()
