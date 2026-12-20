"""Compare four searches on the locked 500-board panel, in isolation from the Arena.

For each mode record complete iterative-deepening traces, fixed-depth work and
16k-node decisions. Use the original SF19 calls except for genuinely new moves.
"""
from contextlib import ExitStack
from time import perf_counter_ns
import argparse, json, os
import chess.engine
import numpy as np
from presearch_quality import (ROOT, BOOT, SEED, COUNT, CAP, JUDGE_NODES, OPTIONS, STOCKFISH,
                              hash_file, evaluate, start, send, read, loss, BUDGET)

SOURCE=ROOT/"runs/single/controls384_million.json"
EXE=ROOT/"engine/super384.exe"
NET=ROOT/"models/super384/live.nnue"
PRED=NET.with_suffix(".nnue.pred")
OUT=ROOT/"runs/super384/quality.json"
MODES=["tuned","fixed","super","classic4"]
DEPTH=5

def trial(e,b,mode,limit):
    send(e,"ucinewgame")
    send(e,"position fen "+b.fen())
    send(e,"isready")
    assert read(e)=="readyok"
    trace={}
    t=perf_counter_ns()
    send(e,"go "+limit)
    while True:
        line=read(e)
        if line.startswith("info depth "):
            parts=line.split()
            def field(k):return parts[parts.index(k)+1]
            depth=int(field("depth"))
            nodes=int(field("nodes"))
            trace.setdefault(str(depth),dict(nodes=nodes,cp=int(field("cp")) if "cp" in parts else None,move=field("pv")))
        elif line.startswith("info string jepa "):
            meta=json.loads(line.removeprefix("info string jepa "))
        elif line.startswith("bestmove "):
            ms=(perf_counter_ns()-t)/1e6
            move=line.split()[1]
            break
    assert meta["mode"]==mode and b.parse_uci(move) in b.legal_moves
    assert trace[str(depth)]["move"]==move
    assert meta["predictions"]==({"classic4":b.legal_moves.count(),"super":1}.get(mode,0))
    return dict(nodes=nodes,move=move,depth=depth,ms=ms,trace=trace,
                **{k:meta[k] for k in ("driftMse","windowCp","attempts","retries","predictions","blendCp") if k in meta})

def measurements(src,modes):
    with ExitStack() as stack:
        players={k:start(stack,EXE,NET,k,16) for k in modes}
        sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
        assert sf.id["name"]=="Stockfish 19"
        sf.configure(OPTIONS)
        for i,row in enumerate(src["boards"]):
            b=chess.Board(row["fen"])
            data={}; fixed={}
            for k in modes[i%len(modes):]+modes[:i%len(modes)]:
                data[k]=trial(players[k],b,k,f"nodes {BUDGET}")
                fixed[k]=trial(players[k],b,k,f"depth {DEPTH}")
            for m in sorted({a["move"] for a in data.values()}-row["judge"].keys()):
                row["judge"][m]=evaluate(sf,b,JUDGE_NODES,chess.Move.from_uci(m))
            for p in data.values():p.update(loss(row,p["move"]))
            row["players"]=data
            row["fixedDepth"]=fixed
            if i%50==0:print("Board",i+1,flush=True)

def verify(src,ref,modes):
    assert len(src["boards"])==len(ref["boards"])
    for row,prev in zip(src["boards"],ref["boards"],strict=True):
        assert row["fen"]==prev["fen"] and row["best"]==prev["best"]
        b=chess.Board(row["fen"])
        old=prev["players"]["million384"]
        assert all(row["players"]["tuned"][k]==old[k] for k in ("move","nodes","depth","loss_cp"))
        for k in modes:
            p=row["players"][k]
            assert p["nodes"]<=BUDGET and all(p[l]==v for l,v in loss(row,p["move"]).items())
            for a in (p,row["fixedDepth"][k]):
                assert a["blendCp"]==old["blend_cp"] and b.parse_uci(a["move"]) in b.legal_moves
                assert a["predictions"]==({"classic4":b.legal_moves.count(),"super":1}.get(k,0))
                if k=="super":assert a["windowCp"] in (20,40,60)
                if k=="fixed":assert a["windowCp"]==40

def summary(rows,modes):
    n=len(rows)
    indices=np.random.default_rng(SEED).integers(n,size=(BOOT,n))
    def mean(x):return round(float(np.mean(x)),5)
    def ci(x):return np.quantile(x[indices].mean(axis=1),[.025,.975]).round(5).tolist()
    result={}
    def field(mode,key,fixed=False):
        return np.array([r["fixedDepth" if fixed else "players"][mode][key] for r in rows])
    for k in modes:
        a=field(k,"loss_cp")
        res=dict(acpl=mean(a),acpl95=ci(a),matchPct=mean(100*field(k,"match")),depth=mean(field(k,"depth")),
                 calls=mean(field(k,"predictions")),nodes5=mean(field(k,"nodes",True)),ms5=mean(field(k,"ms",True)),
                 retries=mean(field(k,"retries")),comparisons={})
        for base in ["tuned","fixed"]:
            if k==base:continue
            delta=a-field(base,"loss_cp")
            nodes=field(k,"nodes",True)-field(base,"nodes",True)
            res["comparisons"][base]=dict(changed=int((field(k,"move")!=field(base,"move")).sum()),
                better=int((delta<0).sum()),worse=int((delta>0).sum()),delta=mean(delta),delta95=ci(delta),
                nodesDelta5=mean(nodes),nodesDelta95=ci(nodes),nodesPct5=mean(100*nodes)/mean(field(base,"nodes",True)))
        result[k]=res
    groups={}
    for width in (20,40,60):
        group=[row for row in rows if row["players"]["super"]["windowCp"]==width]
        if not group:continue
        swings=[]
        for row in group:
            tr=row["fixedDepth"]["tuned"]["trace"]
            for d in (4,5):
                vals=[tr.get(str(j),{}).get("cp") for j in (d-1,d)]
                if None not in vals:swings.append(abs(vals[0]-vals[1]))
        groups[str(width)]=dict(n=len(group),comparisons=len(swings),medianSwing=float(np.median(swings)),
                                exceeded40Pct=mean(100*(np.asarray(swings)>=40)) if swings else None)
    return dict(modes=result,driftGroups=groups)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--smoke",action="store_true")
    cli.add_argument("--check",action="store_true")
    opts=cli.parse_args()
    files=[EXE,NET,PRED,STOCKFISH,SOURCE,ROOT/"bench/super384_quality.py",ROOT/"engine/super384.py"]
    hashes={f.relative_to(ROOT).as_posix():hash_file(f) for f in files}
    for orig,new in (("dozen.nnue",NET),("dozen.predictor",PRED)):
        assert (ROOT/"models/dozen-million"/orig).read_bytes()==new.read_bytes()
    ref=json.loads(SOURCE.read_bytes())
    assert ref["judge_nodes"]==JUDGE_NODES==60000 and ref["budget"]==BUDGET==16000
    assert ref["judge_options"]==OPTIONS and ref["cap"]==CAP and len(ref["boards"])==COUNT==500
    if opts.smoke:ref["boards"]=ref["boards"][:5]
    if opts.check:
        src=json.loads(OUT.read_bytes())
        assert hashes==src["hashes"]
    else:
        src=dict(hashes=hashes,boot=BOOT,seed=SEED,depth=DEPTH,budget=BUDGET,judgeNodes=JUDGE_NODES,boards=json.loads(json.dumps(ref["boards"])))
        measurements(src,MODES)
    verify(src,ref,MODES)
    results=summary(src["boards"],MODES)
    if opts.check:assert results==src["summary"]
    elif not opts.smoke:
        OUT.parent.mkdir(exist_ok=True)
        OUT.write_text(json.dumps(dict(src,summary=results),allow_nan=False),encoding="utf8")
    print(json.dumps(results,indent=2))
