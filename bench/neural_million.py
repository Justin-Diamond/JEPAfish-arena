"""1M neural-only JEPAfish versus cached live blend and fixed NNUE Benchmark.

Run with no arguments to collect only the new decisions and unseen Stockfish
judgments. Use --check to verify the saved diagnostic without engine activity.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path

import neural384_panel as panel
from neural384_panel import (ROOT, RULES, PANEL, EXE, FIXED, FLAGS, STOCKFISH, CAP, COUNT, OPTIONS,
                             SEED, BOOT, BUDGET, JUDGE_NODES, hash_file, evaluate, loss, low_priority)
from classical_panel import NET as BENCH, SOURCE
import chess.engine
import numpy as np

OUT = RULES.with_name("neural-million.json")
WEIGHTS = ROOT/"models/super384/live.nnue"
PRED = WEIGHTS.with_suffix(".nnue.pred")
FIELDS = ("predictions","driftMse","windowCp","attempts","retries")


def load():
    rules,quality,control,pilot=(json.loads(f.read_bytes()) for f in (RULES,PANEL,SOURCE,panel.OUT))
    assert (quality["budget"],quality["judgeNodes"])==(BUDGET,JUDGE_NODES)==(16000,60000)
    assert (pilot["judgeNodes"],pilot["judgeOptions"],pilot["cap"])==(JUDGE_NODES,OPTIONS,CAP)
    assert len({r["source"] for r in quality["boards"]})==COUNT==500
    assert all(rules["hashes"][f.name]==hash_file(f) for f in (PANEL,FIXED,STOCKFISH,BENCH,SOURCE))
    relative=lambda f:f.relative_to(ROOT).as_posix()
    assert all(quality["hashes"][relative(f)]==hash_file(f) for f in (WEIGHTS,PRED,FIXED,STOCKFISH))
    assert all(pilot["hashes"][relative(f)]==hash_file(f) for f in (EXE,STOCKFISH,RULES,PANEL))
    meta=ROOT/"models/dozen-million/dozen.json"
    manifest=json.loads(meta.read_bytes())
    assert manifest["training_games"]==1000000 and manifest["horizon"]==4
    assert manifest["sha256"]==hash_file(WEIGHTS) and manifest["predictor_sha256"]==hash_file(PRED)
    files=[RULES,PANEL,SOURCE,panel.OUT,EXE,FIXED,BENCH,WEIGHTS,PRED,STOCKFISH,meta,Path(__file__).resolve(),
           ROOT/"bench/acpl.py",ROOT/"bench/neural384_panel.py",ROOT/"bench/single_quality.py"]
    refs=[]
    for r,q,c,p in zip(*(x["boards"] for x in (rules,quality,control,pilot)),strict=True):
        assert r["fen"]==q["fen"]==c["fen"]==p["fen"] and r["best"]==q["best"]==c["best"]==p["best"]
        assert all(p["judge"][m]==v for m,v in r["judge"].items())
        live=q["players"]["super"]
        assert all(live[k]==v for k,v in r["players"]["Super JEPAfish"].items())
        blend={k:live[k] for k in (*FIELDS,"move","nodes","depth","blendCp","match","loss_cp",
                                   "forced_cp","forced_loss_cp")}
        blend.update(mode="super",horizon=4)
        bench=dict(r["players"]["Super Benchmark NNUE"],mode="fixed",windowCp=40,predictions=0,
                   blendCp=c["players"]["benchmark384"]["blend_cp"])
        assert bench["blendCp"][1]==blend["blendCp"][1]
        # Only Stockfish scores are reused from the earlier pilot. All three
        # engine arms here use their million-game evaluation checkpoints.
        refs.append(dict(fen=q["fen"],source=q["source"],ply=q["ply"],best=q["best"],judge=p["judge"],
                         players=dict(blend=blend,benchmark=bench)))
    return refs,{relative(f):hash_file(f) for f in files}


def audit(row,ref):
    assert set(row["players"])=={"blend","neural","benchmark"}
    assert all(row["players"][k]==p for k,p in ref["players"].items())
    bench=row["players"]["benchmark"]
    assert bench["nodes"]==BUDGET and all(bench[k]==v for k,v in loss(row,bench["move"]).items())
    a,b,c=bench["blendCp"]
    assert int((a+b)/2)==c
    paired={**row,"players":{k:row["players"][k] for k in ("blend","neural")}}
    panel.audit(paired,ref)
    assert row["players"]["neural"]["nodes"]==row["players"]["blend"]["nodes"]==BUDGET


def measure(refs):
    rows=[]
    with ExitStack() as stack:
        def launch(binary,settings):
            p=stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(binary),cwd=str(binary.parent),timeout=180,creationflags=FLAGS))
            p.configure(settings)
            return p
        sf=launch(STOCKFISH,OPTIONS)
        e=launch(EXE,{"Hash":16,"Threads":1,"Model":str(WEIGHTS),"Mode":"super"})
        assert e.id["name"]=="Super JEPAfish" and sf.id["name"]=="Stockfish 19"
        for i,ref in enumerate(refs,1):
            row={**ref,"judge":dict(ref["judge"]),"players":dict(ref["players"])}
            b=chess.Board(row["fen"])
            result=e.play(b,chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
            info=result.info
            data=json.loads(info["string"].removeprefix("jepa "))
            assert "blendCp" not in data and "rulesCp" not in data
            p={k:data[k] for k in (*FIELDS,"mode","horizon","neuralCp","neuralOnlyCp")}
            m=result.move.uci()
            if m not in row["judge"]:
                row["judge"][m]=evaluate(sf,b,JUDGE_NODES,result.move)
            row["players"]["neural"]=dict(**p,move=m,depth=info["depth"],nodes=info["nodes"],**loss(row,m))
            audit(row,ref)
            rows.append(row)
            if i==1 or i%50==0:
                print(i,"positions",flush=True)
    return rows


def summarize(rows,refs):
    result=panel.summarize(rows,refs)
    draws=np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(a):
        return np.quantile(a[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    def values(name,key):
        return np.array([r["players"][name][key] for r in rows])
    cp=values("benchmark","loss_cp")
    depth=values("benchmark","depth")
    result["means"]["benchmark"]=dict(acpl=float(cp.mean()),acpl95=ci(cp),
        best=round(float(values("benchmark","match").mean())*100,4),depth=float(depth.mean()),
        nodes=float(values("benchmark","nodes").mean()))
    for k in ("neural","blend"):
        d=values(k,"loss_cp")-cp
        dd=values(k,"depth")-depth
        result[k+"VsBenchmark"]=dict(delta=float(d.mean()),delta95=ci(d),
            changed=int(sum(values(k,"move")!=values("benchmark","move"))),
            better=int(sum(d<0)),worse=int(sum(d>0)),depthDelta=float(dd.mean()),depthDelta95=ci(dd))
    return result


def main(check):
    refs,hashes=load()
    metadata=dict(hashes=hashes,positions=COUNT,budget=BUDGET,judgeNodes=JUDGE_NODES,judge="Stockfish 19",
        judgeOptions=OPTIONS,cap=CAP,threads=1,jobs=1,playerHashMB=16,trainingGames=1000000,
        bootstrap=dict(seed=SEED,draws=BOOT,confidence=.95,unit="paired source game"),
        method="Cold 16k-node searches on 500 distinct games. Neural uses live.nnue with its four-ply predictor "
               "in super-neural48.exe. The executable takes its weights at runtime. Blend reuses the same live "
               "checkpoint and predictor with the 50/50 static blend. Benchmark reuses supervised NNUE, "
               "the static blend and fixed 40 cp windows. All judgments use cached or new 60k-node Stockfish 19 "
               "scores on the exact same positions. Each delta is first minus second. Positive ACPL is worse. "
               "Only neuralVsBlend isolates removing the static blend. Intervals omit training-seed uncertainty. "
               "The root neural score, drift and aspiration window must match for every live pair.")
    if check:
        data=json.loads(OUT.read_bytes())
        rows=data["boards"]
        for r,ref in zip(rows,refs,strict=True):
            audit(r,ref)
        summary=summarize(rows,refs)
        assert data==dict(**metadata,**summary,boards=rows)
    else:
        if OUT.exists():
            raise FileExistsError(f"Use --check for {OUT}")
        rows=measure(refs)
        summary=summarize(rows,refs)
        assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
        with OUT.open("x",encoding="utf8") as f:
            json.dump(dict(**metadata,**summary,boards=rows),f,allow_nan=False)
            f.write("\n")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    if not __debug__:
        raise RuntimeError("Assertions required")
    low_priority()
    main(args.check)
