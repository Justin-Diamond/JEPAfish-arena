"""Compare the released, named and standalone grid players on the horizon boards."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
from queue import SimpleQueue
import subprocess
from time import perf_counter_ns, monotonic

import chess
import chess.engine
import numpy as np

from horizon_quality import (OUT, ROOT, STOCKFISH, JUDGE_NODES, SEED, BOOT, CAP, OPTIONS,
                             hash_file, evaluate, start, send, read)

SAVE = OUT.with_name("classic-quality.json")
GRID_COUNT = 64
ENGINES = {
    "classic": ("release/JEPAfish-v1/JEPAfish-v1.exe","models/JEPAfish-v1.nnue","foresight"),
    "named": ("engine/jepa-712.exe","models/named/named712.nnue","tuned"),
    "grid": ("engine/jepa-grid712.exe","models/horizon/grid712.jpc","blended"),
}


def player(stack, name):
    exe, model, mode = ENGINES[name]
    if name != "grid":
        return start(stack, ROOT/exe, ROOT/model, mode,16)
    p = stack.enter_context(subprocess.Popen([str(ROOT/exe)], stdin=subprocess.PIPE,
                                              stdout=subprocess.PIPE,text=True))
    stack.callback(send,p,"quit")
    send(p,"uci")
    while read(p) != "uciok":
        pass
    for k,v in [("Threads",1),("Hash",16),("EvalFile",ROOT/model),("Mode",mode)]:
        send(p,f"setoption name {k} value {v}")
    return p


def search(p,board,name,nodes):
    send(p,"ucinewgame")
    send(p,"position fen "+board.fen())
    send(p,"isready")
    assert read(p)=="readyok"
    t=perf_counter_ns()
    send(p,f"go nodes {nodes}")
    info=meta=None
    while True:
        line=read(p)
        if line.startswith("info depth "):
            info=line.split()
        if line.startswith("info string jepa "):
            meta=json.loads(line[len("info string jepa "):])
        if line.startswith("bestmove "):
            wall=perf_counter_ns()-t
            move=line.split()[1]
            break
    assert chess.Move.from_uci(move) in board.legal_moves and info and meta
    assert meta["mode"] == ENGINES[name][2]
    x={k:int(info[info.index(k)+1]) for k in ("nodes","depth","time")}
    return dict(move=move,nodes=x["nodes"],depth=x["depth"],uci_ms=x["time"],wall_ms=wall/1e6,
                calls=meta.get("predictions",0),horizon=meta.get("horizon"))


def compare(item,worker):
    i,r=item
    board=chess.Board(r["fen"])
    players,sf=worker
    names=list(ENGINES) if i<GRID_COUNT else ["classic","named"]
    settings=[(n,b) for n in names for b in [45000,60000]]
    new={}
    for n,b in settings[i%len(settings):]+settings[:i%len(settings)]:
        new[n+("_deep" if b==60000 else "")]=search(players[n],board,n,b)
    for move in sorted({a["move"] for a in new.values()}-r["judge"].keys()):
        r["judge"][move]=evaluate(sf,board,JUDGE_NODES,chess.Move.from_uci(move))
    best=r["best"]
    for k,a in new.items():
        move=a["move"]
        a["match"]=move==best["move"]
        a["forced_cp"]=r["judge"][move]["cp"]
        a["loss_cp"]=0 if a["match"] else max(0,min(CAP,best["cp"]-a["forced_cp"]))
        a["forced_loss_cp"]=max(0,min(CAP,r["judge"][best["move"]]["cp"]-a["forced_cp"]))
        r["players"][k]=a
    return r


def collect(jobs):
    base=json.loads(OUT.read_bytes())
    assert base["judge_nodes"]==JUDGE_NODES and base["judge_options"]==OPTIONS and base["cap"]==CAP
    assert all(hash_file(ROOT/k)==v for k,v in base["sha256"].items())
    files=[OUT,STOCKFISH,ROOT/"models/JEPAfish-v1.nnue.pred",*[ROOT/p for e in ENGINES.values() for p in e[:2]]]
    def hashes():
        return {p.relative_to(ROOT).as_posix():hash_file(p) for p in files}
    initial=hashes()
    ready=SimpleQueue()
    began=monotonic()
    with ExitStack() as stack:
        for _ in range(jobs):
            engines={k:player(stack,k) for k in ENGINES}
            sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"]=="Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((engines,sf))
        def task(item):
            worker=ready.get()
            try:
                return compare(item,worker)
            finally:
                ready.put(worker)
        with ThreadPoolExecutor(jobs) as pool:
            for i,r in enumerate(pool.map(task,enumerate(base["boards"])),1):
                if i in (1,6,24,48,64) or i%100==0:
                    print(i,round(monotonic()-began,1),"seconds",flush=True)
    assert hashes()==initial
    return dict(sha256=initial,jobs=jobs,engines=ENGINES,base="runs/horizon/quality.json",
                positions=base["positions"],grid_positions=GRID_COUNT,judge=base["judge"],
                judge_options=OPTIONS,judge_nodes=JUDGE_NODES,cap=CAP,bootstrap=base["bootstrap"],
                method=base["method"],source_games=base["source_games"],sample=base["sample"],
                reused_judge_searches=base["judge_searches"],
                judge_searches=sum(1+len(r["judge"]) for r in base["boards"]),boards=base["boards"])


def summarize(rows, grid):
    n=len(rows)
    assert n==len({r["source"] for r in rows})
    draws=np.random.default_rng(SEED).integers(n,size=(BOOT,n))
    def ci(v):
        return np.quantile(v[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    means, comparisons, scores={},{},{}
    for nodes in (45000,60000):
        names=["classic","named","tuned","policy"]+(["grid"] if grid else [])
        names=[name+("_deep" if nodes==60000 else "") for name in names]
        if nodes==45000:
            names.append("six")
        for name in names:
            data=[r["players"][name] for r in rows]
            x=scores[name]={k:np.array([a[k] for a in data]) for k in data[0]}
            for r,a in zip(rows,data):
                best=r["best"]
                cp=r["judge"][a["move"]]["cp"]
                assert cp==a["forced_cp"] and a["match"]==(best["move"]==a["move"])
                assert a["loss_cp"]==(0 if a["match"] else max(0,min(CAP,best["cp"]-cp)))
                assert 0<a["nodes"]<=nodes
            m=means[name]=dict(budget=nodes,match_pct=float(x["match"].mean()*100),
                               active_count=int((x["calls"]>0).sum()))
            if name.startswith("classic"):
                m["forecast_horizons"]=dict(Counter(a["horizon"] for a in data))
            for label,k in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),("mean_depth","depth"),
                            ("mean_nodes","nodes"),("mean_uci_ms","uci_ms"),("mean_wall_ms","wall_ms"),
                            ("mean_calls","calls")):
                m[label]=round(float(x[k].mean()),5)
                m[label+"_95"]=ci(x[k])
            print(n,name,m["acpl"],m["acpl_95"],"depth",m["mean_depth"],"ms",m["mean_wall_ms"])
        for a,b in combinations(names,2):
            xa,xb=scores[a],scores[b]
            diff=xa["loss_cp"]-xb["loss_cp"]
            forced=xb["forced_cp"]-xa["forced_cp"]
            changed=xa["move"]!=xb["move"]
            assert not diff[~changed].any() and not forced[~changed].any()
            comparisons[a+"_vs_"+b]=dict(earlier=a,later=b,changed=int(changed.sum()),
                                         acpl_saved=round(float(diff.mean()),5),acpl_saved_95=ci(diff),
                                         forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=ci(forced))
    return dict(positions=n,means=means,summary=list(comparisons.values()))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--summarize",action="store_true",help="Verify and re-tabulate saved judgments")
    cli.add_argument("--jobs",type=int,default=6,choices=range(1,7))
    args=cli.parse_args()
    result=json.loads(SAVE.read_bytes()) if args.summarize else collect(args.jobs)
    assert result["grid_positions"]==GRID_COUNT
    assert all(hash_file(ROOT/k)==v for k,v in result["sha256"].items())
    result["analysis_sha256"]=hash_file(Path(__file__))
    result["notes"]=("The grid subset is the first 64 of the same 500 boards. Compare only within each table. "
                     "Classic calls count forecasted children, policy calls count ordering network evaluations. "
                     "Grid uses its CNN as evaluator, with no ordering policy. Timing is descriptive under "
                     "concurrent load. Horizon player timings came from the original study.")
    result["full"]=summarize(result["boards"],False)
    result["grid_subset"]=summarize(result["boards"][:GRID_COUNT],True)
    tmp=SAVE.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    tmp.replace(SAVE)
