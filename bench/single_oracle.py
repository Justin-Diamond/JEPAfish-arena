"""Measure retrospective horizon headroom. Do not train or tune on these boards."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from queue import SimpleQueue
from tempfile import TemporaryDirectory
import argparse
import json
import numpy as np
import chess
import chess.engine

from single_quality import (EXE, MODEL, OUT as SOURCE, ROOT, COUNT, BOOT, SEED, JUDGE_NODES,
                            LIMITS, OPTIONS, CAP, STOCKFISH, hash_file, start, search,
                            loss, evaluate)

OUT=SOURCE.with_name("oracle.json")
H=(4,6,8)


def folded(tmp,h):
    # The fixed-six engine adds no horizon offset. Fold the same signed
    # 64-vector into first-layer biases once, leaving all weights unchanged.
    raw=np.fromfile(MODEL.with_suffix(".nnue.pred"),dtype="<f4")
    assert raw.size==91912 and h in (4,8)
    raw[64*712:64*713]+=np.tile(np.array([.125,-.125],dtype=np.float32),32)*((h-6)/2)
    net=Path(tmp)/f"control{h}.nnue"
    net.write_bytes(MODEL.read_bytes())
    raw.tofile(net.with_suffix(".nnue.pred"))
    return net


def one(i,row,players,sf):
    board=chess.Board(row["fen"])
    choices=[(h,b) for b in LIMITS for h in (4,8)]
    fresh={}
    j=i%len(choices)
    for h,b in choices[j:]+choices[:j]:
        reading=search(players[h],board,"fixed",b)
        assert reading["horizon"]==6
        reading["horizon"]=h
        fresh[f"fixed{h}"+LIMITS[b]]=reading
    for m in sorted({a["move"] for a in fresh.values()}-row["judge"].keys()):
        row["judge"][m]=evaluate(sf,board,JUDGE_NODES,chess.Move.from_uci(m))
    for name,a in fresh.items():
        a.update(loss(row,a["move"]))
        row["players"][name]=a


def collect(jobs):
    source=json.loads(SOURCE.read_bytes())
    assert all(hash_file(ROOT/k)==v for k,v in source["sha256"].items())
    assert source["judge_nodes"]==JUDGE_NODES and source["judge_options"]==OPTIONS
    hashes={f.relative_to(ROOT).as_posix():hash_file(f) for f in
            [SOURCE,EXE,MODEL,MODEL.with_suffix(".nnue.pred"),STOCKFISH,ROOT/"bench/single_quality.py"]}
    ready=SimpleQueue()
    with TemporaryDirectory() as temp, ExitStack() as stack:
        paths={h:folded(temp,h) for h in (4,8)}
        folded_hashes={h:hash_file(net.with_suffix(".nnue.pred")) for h,net in paths.items()}
        for _ in range(jobs):
            players={h:start(stack,EXE,net,"fixedsix",16) for h,net in paths.items()}
            sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"]=="Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((players,sf))
        def worker(item):
            engines=ready.get()
            try:
                one(*item,*engines)
            finally:
                ready.put(engines)
        with ThreadPoolExecutor(jobs) as pool:
            for n,_ in enumerate(pool.map(worker,enumerate(source["boards"])),1):
                if n%100==0:
                    print(n,flush=True)
    assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
    return dict(sha256=hashes,folded_pred_sha256=folded_hashes,positions=COUNT,jobs=jobs,judge="Stockfish 19",
                judge_options=OPTIONS,judge_nodes=JUDGE_NODES,cap=CAP,bootstrap=source["bootstrap"],
                reused_judge_searches=source["judge_searches"],
                judge_searches=sum(1+len(r["judge"]) for r in source["boards"]),
                method=source["method"],boards=source["boards"])


def summarize(result):
    rows=result["boards"]
    assert len(rows)==COUNT==len({r["source"] for r in rows})
    draws=np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def estimate(v):
        return dict(mean=round(float(v.mean()),5),
                    ci95=np.quantile(v[draws].mean(1),[.025,.975]).round(5).tolist())
    outcome={}
    for nodes,suffix in LIMITS.items():
        keys=["fixed4"+suffix,"fixed"+suffix,"fixed8"+suffix]
        candidates=[[r["players"][key] for key in keys] for r in rows]
        actual=[r["players"]["single"+suffix] for r in rows]
        for r,options,a in zip(rows,candidates,actual):
            for opt in [*options,a]:
                assert all(opt[k]==v for k,v in loss(r,opt["move"]).items())
            assert [opt["horizon"] for opt in options]==list(H)
        # Validate choices at each horizon against the actual implementation,
        # which adds the offset after W1*x + bias rather than before the dot.
        checks={}
        for j,h in enumerate(H):
            comparisons=[(opts[j],a) for opts,a in zip(candidates,actual) if a["horizon"]==h]
            checks[str(h)]={"count":len(comparisons),**{k+"_mismatches":sum(x[k]!=y[k] for x,y in comparisons)
                             for k in ("move","depth","nodes","bias_cp")}}
        cp=np.array([[opt["loss_cp"] for opt in opts] for opts in candidates])
        vals=np.array([a["loss_cp"] for a in actual])
        moves=np.array([[opt["move"] for opt in opts] for opts in candidates])
        count=Counter(len(set(x)) for x in moves.tolist())
        best=cp.min(1)
        winners=cp==best[:,None]
        winner_count=winners.sum(1)
        for r,eligible,val,low in zip(rows,winners,vals,best):
            r.setdefault("oracle",{})[str(nodes)]=dict(best_horizons=[h for h,w in zip(H,eligible) if w],
                min_loss_cp=int(low),adaptive_excess_cp=int(val-low))
        report=dict(parity=checks,distinct_moves=dict(sorted(count.items())),
                    same_move=int((moves==moves[:,0:1]).all(1).sum()),
                    loss_tied_all=int((winner_count==3).sum()),
                    unique_best={str(h):int((winners[:,j]&(winner_count==1)).sum()) for j,h in enumerate(H)},
                    two_way_tie=int((winner_count==2).sum()),
                    fixed_acpl={str(h):estimate(cp[:,j]) for j,h in enumerate(H)},
                    adaptive_acpl=estimate(vals),oracle_acpl=estimate(best),
                    improvable_count=int((vals>best).sum()),improvable_pct=round(float((vals>best).mean()*100),4),
                    improvable_10cp=int((vals-best>=10).sum()),
                    oracle_saving_vs_adaptive=estimate(vals-best),
                    oracle_saving_vs_fixed={str(h):estimate(cp[:,j]-best) for j,h in enumerate(H)})
        outcome[str(nodes)]=report
    result["interpretation"]=("Retrospective minimum loss among three move choices judged by Stockfish. "
        "A diagnostic upper bound on this sample. No selector was trained. Fixed 4 and 8 use temporary signed offsets "
        "folded into the shared predictor's 64 biases then called via fixedsix. See parity for roundoff checks.")
    return outcome


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--jobs",type=int,default=4,choices=range(1,5))
    cli.add_argument("--summarize",action="store_true")
    args=cli.parse_args()
    result=json.loads(OUT.read_bytes()) if args.summarize else collect(args.jobs)
    assert all(hash_file(ROOT/k)==v for k,v in result["sha256"].items())
    result["summary"]=summarize(result)
    result["analysis_sha256"]=hash_file(Path(__file__))
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(OUT)
    print(result["summary"],flush=True)
