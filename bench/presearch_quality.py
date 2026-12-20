"""Matched 16k node panel of JEPAfish presearch variants. Stockfish 19 judges at 60k nodes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from queue import SimpleQueue
from time import monotonic, perf_counter_ns, sleep
import json

import chess
import chess.engine
import numpy as np

from single_extended import (ROOT, OUT as SOURCE, BOOT, SEED, COUNT, CAP, JUDGE_NODES, OPTIONS,
                             STOCKFISH, hash_file, evaluate, start, send, read, loss)
from single_quality import horizon

OUT=SOURCE.with_name("presearch_quality.json")
BUDGET=16000
JOBS=2
NAMED=ROOT/"models/named"
PRE=ROOT/"models/presearch"
SMALL=ROOT/"engine/jepa-520.exe"
WIDE=ROOT/"engine/jepa-712.exe"
EXE=ROOT/"engine/jepa-presearch.exe"
SHARED=PRE/"shared520.nnue"
THREE=PRE/"three520.nnue"
PLAYERS={
    "off":(SMALL,NAMED/"structure-nq.nnue","tuned"),
    "ordering":(EXE,SHARED,"ordering"),
    "order6":(EXE,SHARED,"order6"),
    "three":(EXE,THREE,"ordering"),
    "foresight":(EXE,SHARED,"foresight"),
    "structure712":(WIDE,NAMED/"structure712.nnue","tuned"),
    "predictive712":(WIDE,NAMED/"predictive712.nnue","tuned"),
    "structure-p":(SMALL,NAMED/"structure-p.nnue","tuned"),
    "structure-n":(SMALL,NAMED/"structure-n.nnue","tuned"),
    "structure-q":(SMALL,NAMED/"structure-q.nnue","tuned"),
    "named10":(SMALL,NAMED/"named10.nnue","tuned"),
    "named520":(SMALL,NAMED/"named520.nnue","tuned"),
}


def search(engine,b,k):
    send(engine,"ucinewgame")
    send(engine,"position fen "+b.fen())
    send(engine,"isready")
    assert read(engine)=="readyok"
    t=perf_counter_ns()
    info=meta=None
    send(engine,f"go nodes {BUDGET}")
    while True:
        line=read(engine)
        if line.startswith("info depth "):
            info=line.split()
        elif line.startswith("info string jepa "):
            meta=json.loads(line.removeprefix("info string jepa "))
        elif line.startswith("bestmove "):
            elapsed=perf_counter_ns()-t
            move=line.split()[1]
            break
    assert info and meta and meta["mode"]==PLAYERS[k][2] and chess.Move.from_uci(move) in b.legal_moves,(k,meta,b.fen())
    nodes,depth,ms=[int(info[info.index(f)+1]) for f in ("nodes","depth","time")]
    assert 0<nodes<=BUDGET
    mode=meta["mode"]
    calls=meta["predictions"]
    if mode in ("ordering","order6"):
        quiet=sum(not b.is_capture(m) and m.promotion is None for m in b.legal_moves)
        assert calls==quiet and "forecastBiasCp" not in meta and "forecastDeltaCp" not in meta,(k,b.fen(),meta,quiet)
        assert not meta.get("leafForecasts") and not meta.get("internalForecasts")
    elif mode=="foresight":
        assert calls==b.legal_moves.count() and abs(meta["forecastBiasCp"])<=16
    else:
        assert calls==0
    h=meta.get("horizon")
    if mode!="tuned":
        assert h==(6 if k=="order6" else horizon(b)),(k,h,b.fen())
    return dict(move=move,nodes=nodes,depth=depth,uci_ms=ms,wall_ms=elapsed/1e6,calls=calls,
                horizon=h,bias_cp=meta.get("forecastBiasCp"),blend_cp=meta["blendCp"])


def task(index,row,worker):
    engines,sf=worker
    b=chess.Board(row["fen"])
    names=list(engines)
    j=index%len(names)
    players=row["players"]={k:search(engines[k],b,k) for k in names[j:]+names[:j]}
    for key in ("ordering","order6","three","foresight"):
        assert players[key]["blend_cp"]==players["off"]["blend_cp"]
    for move in sorted({a["move"] for a in players.values()}-row["judge"].keys()):
        row["judge"][move]=evaluate(sf,b,JUDGE_NODES,chess.Move.from_uci(move))
    for a in players.values():
        a.update(loss(row,a["move"]))


def collect():
    source=json.loads(SOURCE.read_bytes())
    assert source["judge_nodes"]==JUDGE_NODES and source["judge_options"]==OPTIONS and source["cap"]==CAP
    assert source["bootstrap"]["seed"]==SEED and source["bootstrap"]["draws"]==BOOT
    assert source["analysis_sha256"]==hash_file(ROOT/"bench/single_extended.py")
    assert source["sha256"][STOCKFISH.relative_to(ROOT).as_posix()]==hash_file(STOCKFISH)
    assert source["judge_searches"]==sum(1+len(r["judge"]) for r in source["boards"])
    assert SHARED.read_bytes()==THREE.read_bytes()==PLAYERS["off"][1].read_bytes()
    files={SOURCE,STOCKFISH,PRE/"training.json",ROOT/"bench/single_quality.py",ROOT/"bench/single_extended.py"}
    for exe,net,mode in PLAYERS.values():
        files.update([exe,net])
        if mode=="tuned":
            assert not net.with_suffix(".nnue.pred").exists()
        else:
            p=net.with_suffix(".nnue.pred")
            assert p.stat().st_size==4*67144*(1 if net==SHARED else 3)
            files.add(p)
    for _ in range(120):
        if all(p.is_file() for p in files):break
        sleep(1)
    hashes={p.relative_to(ROOT).as_posix():hash_file(p) for p in sorted(files)}
    rows=[{k:r[k] for k in ("index","source","fen","ply","best","judge")} for r in source["boards"]]
    ready=SimpleQueue()
    began=monotonic()
    with ExitStack() as stack:
        for _ in range(JOBS):
            engines={k:start(stack,*args,16) for k,args in PLAYERS.items()}
            sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"]=="Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((engines,sf))
        def one(item):
            worker=ready.get()
            try:
                task(*item,worker)
            finally:
                ready.put(worker)
        with ThreadPoolExecutor(JOBS) as pool:
            for i,_ in enumerate(pool.map(one,enumerate(rows)),1):
                if i==1 or i%50==0:
                    print(i,round(monotonic()-began,1),"s",flush=True)
    assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
    return dict(sha256=hashes,positions=COUNT,jobs=JOBS,budget=BUDGET,threads_per_engine=1,player_hash_mb=16,
                judge="Stockfish 19",judge_options=OPTIONS,judge_nodes=JUDGE_NODES,cap=CAP,bootstrap=source["bootstrap"],
                engines={k:[p.relative_to(ROOT).as_posix() for p in args[:2]]+[args[2]] for k,args in PLAYERS.items()},
                reused_judge_searches=source["judge_searches"],judge_searches=sum(1+len(r["judge"]) for r in rows),
                method=source["method"],boards=rows)


def summarize(result):
    rows=result["boards"]
    assert len(rows)==COUNT==len({r["source"] for r in rows})
    draws=np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    means,players,summary={},{},[]
    for k in PLAYERS:
        data=[r["players"][k] for r in rows]
        for row,a in zip(rows,data):
            assert all(a[f]==v for f,v in loss(row,a["move"]).items())
        x=players[k]={f:np.asarray([a[f] for a in data]) for f in data[0]}
        m=means[k]=dict(match_pct=round(float(x["match"].mean()*100),5))
        for key,f in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),("mean_depth","depth"),
                      ("mean_nodes","nodes"),("mean_uci_ms","uci_ms"),("mean_wall_ms","wall_ms"),("mean_calls","calls")):
            m[key]=round(float(x[f].mean()),5)
            m[key+"_95"]=ci(x[f])
        if x["calls"].sum():
            m["mean_horizon"]=float(x["horizon"].mean())
            m["forecast_horizons"]=dict(sorted(Counter(str(h) for h in x["horizon"]).items()))
        print(k,m["acpl"],m["mean_depth"],m["mean_wall_ms"],m.get("mean_horizon"),flush=True)
    pairs=[("off",k) for k in PLAYERS if k!="off"]+[("three","ordering"),("order6","ordering"),
        ("foresight","ordering"),("structure712","predictive712"),("named10","structure-p"),
        ("structure-p","structure-n"),("structure-p","structure-q"),("structure-p","off")]
    for a,b in pairs:
        x,y=players[a],players[b]
        d=x["loss_cp"]-y["loss_cp"]
        changed=x["move"]!=y["move"]
        assert not d[~changed].any()
        forced=y["forced_cp"]-x["forced_cp"]
        summary.append(dict(earlier=a,later=b,changed=int(changed.sum()),
            acpl_saved=round(float(d.mean()),5),acpl_saved_95=ci(d),depth_added=round(float((y["depth"]-x["depth"]).mean()),5),
            forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=ci(forced),
            forced_better_10cp=int((forced>=10).sum()),forced_worse_10cp=int((forced<=-10).sum())))
    result.update(means=means,summary=summary,analysis_sha256=hash_file(Path(__file__)),
                  notes="Alternating search order, cold starts. Quiet root ordering uses candidate forecasts only to rank moves. Each root neural and rules blend matched off. No forecast bias in ordering modes. Foresight directly adjusts candidate scores. Times under concurrent host load. Individual paired intervals without multiple-comparison correction.")


if __name__=="__main__":
    result=collect()
    summarize(result)
    OUT.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print("New judge searches",result["judge_searches"]-result["reused_judge_searches"])
