"""Separate predictive training from live window selection at fixed search depth.

Use the same search executable, cold 16 MiB table, one thread and locked boards.
The depth-five traces must reproduce the earlier JEPA runs. Rotating the order
balances incidental timing effects. Node counts are the primary work metric.
"""
import argparse
from contextlib import ExitStack
import json

import chess
import numpy as np
from super384_quality import BOOT, SEED, EXE, NET, PRED, OUT as PANEL, ROOT, trial, start, hash_file

FIXED = ROOT / "runs/super384/rules-panel.json"
LABELS = ROOT / "runs/single/controls384_four.json"
CONTROL = ROOT / "models/benchmark384-million/benchmark.nnue"
SAVE = ROOT / "runs/super384/training-work.json"
CONFIG = {"nnue": (CONTROL,"fixed"), "trained": (NET,"fixed"), "live": (NET,"super")}
DEPTHS = (5,6)


def measure(source):
    with ExitStack() as stack:
        players = {key:start(stack,EXE,net,mode,16) for key,(net,mode) in CONFIG.items()}
        rows = []
        for i,r in enumerate(source):
            b = chess.Board(r["fen"])
            row = {"source":r["source"],"fen":r["fen"]}
            for depth in DEPTHS:
                record = {}
                keys=list(CONFIG)
                if (i//3)%2: keys.reverse()
                j=(i+depth)%len(keys)
                for k in keys[j:]+keys[:j]:
                    record[k]=trial(players[k],b,CONFIG[k][1],"depth "+str(depth))
                row[str(depth)]=record
            rows.append(row)
            if (i+1)%25==0: print(i+1,"positions",flush=True)
    return rows


def summarize(rows,source,labels,fixed):
    assert len(rows)==len(set(r["source"] for r in rows))==500
    for row,previous,ref,cur in zip(rows,source,labels,fixed,strict=True):
        assert row["fen"]==previous["fen"]==ref["fen"]==cur["fen"]
        assert row["source"]==previous["source"]==ref["source"]
        b=chess.Board(row["fen"])
        for d in DEPTHS:
            for k,v in row[str(d)].items():
                old=ref["players"]["benchmark384" if k=="nnue" else "million384"]
                assert v["blendCp"]==old["blend_cp"] and b.parse_uci(v["move"]) in b.legal_moves
                assert v["predictions"]==int(k=="live")
                assert v["windowCp"]==(previous["players"]["super"]["windowCp"] if k=="live" else 40)
                assert v["depth"]==d and v["nodes"]==v["trace"][str(d)]["nodes"]
                if d==5 and k!="nnue":
                    check=previous["fixedDepth"][CONFIG[k][1]]
                    assert all(v[x]==check[x] for x in ("trace","move","nodes","attempts","retries"))
    ix=np.random.default_rng(SEED).integers(500,size=(BOOT,500))
    def pair(x,y):
        diff=x-y
        lo,hi=np.quantile(diff[ix].mean(1),[.025,.975])
        return dict(delta=round(float(diff.mean()),5),lo=round(float(lo),5),hi=round(float(hi),5),
                    lower=int((diff<0).sum()),higher=int((diff>0).sum()))
    result={}
    for d in DEPTHS:
        def data(k,f):
            return np.array([r[str(d)][k][f] for r in rows])
        tab={}
        for f in ("nodes","retries","ms"):
            n,t,l=(data(k,f) for k in CONFIG)
            a,b=n[ix].mean(1),t[ix].mean(1)
            tab[f]={k:round(float(data(k,f).mean()),5) for k in CONFIG}
            tab[f].update(training=pair(t,n),liveEffect=pair(l,t),combined=pair(l,n))
            if f=="nodes":
                tab[f]["trainingPct"]=[round(float(v),3) for v in (100*(t.mean()/n.mean()-1),*np.percentile(100*(b/a-1),[2.5,97.5]))]
        result[str(d)]=tab
    for name,x,y in (("training","Fixed window","Super Benchmark NNUE"),
                     ("live","Super JEPAfish","Fixed window"),("both","Super JEPAfish","Super Benchmark NNUE")):
        a,b=([r["players"][k] for r in fixed] for k in (x,y))
        result[name]=pair(np.array([r["loss_cp"] for r in a]),np.array([r["loss_cp"] for r in b]))
        result[name]["moves"]=sum(i["move"]!=j["move"] for i,j in zip(a,b))
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    check=cli.parse_args().check
    source,labels,fixed=(json.loads(p.read_bytes())["boards"] for p in (PANEL,LABELS,FIXED))
    stamp={p.relative_to(ROOT).as_posix():hash_file(p) for p in (EXE,NET,PRED,CONTROL,PANEL,LABELS,FIXED)}
    if check:
        saved=json.loads(SAVE.read_bytes())
        assert saved["hashes"]==stamp
        rows=saved["boards"]
    else:
        rows=measure(source)
    stats=summarize(rows,source,labels,fixed)
    if check:
        assert stats==saved["stats"]
    else:
        SAVE.write_text(json.dumps(dict(hashes=stamp,seed=SEED,boot=BOOT,stats=stats,boards=rows))+"\n",encoding="utf8")
    print(json.dumps(stats))
