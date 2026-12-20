"""Test named 520 and latent drift selection against fixed-board controls."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
from queue import SimpleQueue
from time import perf_counter_ns

import chess
import chess.engine
import numpy as np

from single_quality import (ROOT, BOOT, SEED, COUNT, CAP, JUDGE_NODES, OPTIONS, STOCKFISH,
                            hash_file, evaluate, start, send, read, loss, LIMITS, MODEL, EXE)
from single_oracle import OUT as SOURCE

OUT=SOURCE.with_name("extended.json")
DRIFT=SOURCE.with_name("drift.json")
SMALL=ROOT/"models/named/named520.nnue"
ENGINES={
    "named520":(ROOT/"engine/jepa-520.exe",SMALL,"tuned"),
    "named712":(EXE,MODEL,"tuned"),
    "drift":(ROOT/"engine/jepa-drift.exe",MODEL,"drift"),
}


def query(engine,board,k,budget,thresholds):
    send(engine,"ucinewgame")
    send(engine,"position fen "+board.fen())
    send(engine,"isready")
    assert read(engine)=="readyok"
    info=meta=None
    t=perf_counter_ns()
    send(engine,f"go nodes {budget}")
    while True:
        line=read(engine)
        if line.startswith("info depth "):
            info=line.split()
        if line.startswith("info string jepa "):
            meta=json.loads(line.removeprefix("info string jepa "))
        if line.startswith("bestmove "):
            wall=perf_counter_ns()-t
            move=line.split()[1]
            break
    assert info and meta and meta["mode"]==ENGINES[k][2]
    assert chess.Move.from_uci(move) in board.legal_moves
    nodes,depth,ms=[int(info[info.index(f)+1]) for f in ("nodes","depth","time")]
    assert 0<nodes<=budget
    calls=meta["predictions"]
    result=dict(move=move,nodes=nodes,depth=depth,uci_ms=ms,wall_ms=wall/1e6,calls=calls)
    if k=="drift":
        d=meta["driftMse"]
        h=8 if d<=thresholds["threshold_low"] else 4 if d>=thresholds["threshold_high"] else 6
        assert meta["horizon"]==h and meta["calibrationForecasts"]==1
        assert calls==board.legal_moves.count()
        result.update(horizon=h,drift_mse=d,calibration_calls=1,bias_cp=meta["forecastBiasCp"])
    else:
        assert not calls
    return result


def one(index,row,workers,thresholds):
    board=chess.Board(row["fen"])
    new={}
    engines,sf=workers
    tests=[(k,n) for n in LIMITS for k in engines]
    j=index%len(tests)
    for k,n in tests[j:]+tests[:j]:
        tail=LIMITS[n]
        a=query(engines[k],board,k,n,thresholds)
        if k=="named712":
            reference=row["players"]["off"+tail]
            assert all(a[f]==reference[f] for f in ("move","depth","nodes"))
        if k=="drift":
            reference=row["players"][{4:"fixed4",6:"fixed",8:"fixed8"}[a["horizon"]]+tail]
            a["replay_match"]={f:a[f]==reference[f] for f in ("move","depth","nodes","bias_cp")}
        new[k+tail]=a
    for m in sorted({a["move"] for a in new.values()}-row["judge"].keys()):
        row["judge"][m]=evaluate(sf,board,JUDGE_NODES,chess.Move.from_uci(m))
    for name,a in new.items():
        a.update(loss(row,a["move"]))
        row["players"][name]=a


def collect(jobs):
    source=json.loads(SOURCE.read_bytes())
    assert all(hash_file(ROOT/k)==v for k,v in source["sha256"].items())
    assert source["analysis_sha256"]==hash_file(ROOT/"bench/single_oracle.py")
    assert source["judge_nodes"]==JUDGE_NODES and source["judge_options"]==OPTIONS and source["cap"]==CAP
    meta=SMALL.with_suffix(".json")
    trained=json.loads(meta.read_bytes())
    assert trained["sha256"]==hash_file(SMALL) and trained["training_games"]==48000
    assert trained["evaluator_parameters"]==204629 and not SMALL.with_suffix(".nnue.pred").exists()
    drift=json.loads(DRIFT.read_bytes())
    assert drift["source_sha256"]==hash_file(MODEL.with_suffix(".nnue.pred"))
    files=[SOURCE,DRIFT,meta,*[q for args in ENGINES.values() for q in args[:2]]]
    hashes=source["sha256"].copy()
    hashes.update({p.relative_to(ROOT).as_posix():hash_file(p) for p in files})
    ready=SimpleQueue()
    with ExitStack() as stack:
        for _ in range(jobs):
            engines={k:start(stack,*args,16) for k,args in ENGINES.items()}
            sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"]=="Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((engines,sf))
        def worker(item):
            w=ready.get()
            try:
                one(*item,w,drift)
            finally:
                ready.put(w)
        with ThreadPoolExecutor(jobs) as pool:
            for n,_ in enumerate(pool.map(worker,enumerate(source["boards"])),1):
                if n==1 or n%100==0:
                    print(n,flush=True)
    assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
    return dict(sha256=hashes,positions=COUNT,jobs=jobs,judge="Stockfish 19",
                engines={k:[p.relative_to(ROOT).as_posix() for p in args[:2]]+[args[2]] for k,args in ENGINES.items()},
                judge_options=OPTIONS,judge_nodes=JUDGE_NODES,cap=CAP,bootstrap=source["bootstrap"],
                reused_judge_searches=source["judge_searches"],
                judge_searches=sum(1+len(r["judge"]) for r in source["boards"]),
                method=source["method"],drift=drift,boards=source["boards"])


def summarize(result):
    rows=result["boards"]
    assert len(rows)==COUNT==len({r["source"] for r in rows})
    draws=np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    means,summary={},[]
    for nodes,tail in LIMITS.items():
        players={}
        for k in [*ENGINES,"fixed","single","classic48"]:
            data=[r["players"][k+tail] for r in rows]
            for r,a in zip(rows,data):
                assert all(a[f]==v for f,v in loss(r,a["move"]).items())
            x=players[k]={f:np.asarray([a[f] for a in data]) for f in data[0]}
            m=means[k+tail]=dict(budget=nodes,match_pct=round(float(x["match"].mean()*100),5))
            for label,f in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),("mean_depth","depth"),
                            ("mean_wall_ms","wall_ms"),("mean_uci_ms","uci_ms"),("mean_calls","calls")):
                m[label]=round(float(x[f].mean()),5)
                m[label+"_95"]=ci(x[f])
            if k=="drift":
                m["mean_horizon"]=float(x["horizon"].mean())
                m["forecast_horizons"]=dict(sorted(Counter(str(h) for h in x["horizon"]).items()))
                m["folded_mismatches"]={f:sum(not a["replay_match"][f] for a in data)
                                         for f in ("move","depth","nodes","bias_cp")}
                m["changed_horizon"]=sum(int(a["horizon"]!=r["players"]["single"+tail]["horizon"])
                                        for r,a in zip(rows,data))
                m["suboptimal_count"]=sum(int(a["loss_cp"]>r["oracle"][str(nodes)]["min_loss_cp"])
                                         for r,a in zip(rows,data))
        for a,b in (("named712","named520"),("classic48","named520"),("single","drift"),("fixed","drift"),
                    ("named712","drift"),("classic48","drift")):
            x,y=players[a],players[b]
            d=x["loss_cp"]-y["loss_cp"]
            changed=x["move"]!=y["move"]
            assert not d[~changed].any()
            forced=y["forced_cp"]-x["forced_cp"]
            summary.append(dict(earlier=a+tail,later=b+tail,changed=int(changed.sum()),
                acpl_saved=round(float(d.mean()),5),acpl_saved_95=ci(d),
                forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=ci(forced),
                forced_better_10cp=int((forced>=10).sum()),forced_worse_10cp=int((forced<=-10).sum())))
    result.update(means=means,summary=summary,
                  notes="Cold 45k/60k decisions. Timings for named520, named712 and drift were collected in this run. Earlier fixed, single and classic48 are reused from separate timings. Mean calls counts candidate forecasts, and drift has one additional calibration call per board.")
    for k,m in means.items():
        print(k,m["acpl"],m["mean_depth"],m["mean_wall_ms"],m.get("forecast_horizons"))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--jobs",type=int,default=4,choices=range(1,5))
    cli.add_argument("--summarize",action="store_true")
    args=cli.parse_args()
    result=json.loads(OUT.read_bytes()) if args.summarize else collect(args.jobs)
    assert all(hash_file(ROOT/k)==v for k,v in result["sha256"].items())
    summarize(result)
    result["analysis_sha256"]=hash_file(Path(__file__))
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(OUT)
