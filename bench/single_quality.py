"""Isolate the effect of the named 712's live forecast on 500 matched boards."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
from queue import SimpleQueue
from time import perf_counter_ns, monotonic

import chess
import chess.engine
import numpy as np

from horizon_quality import (BASE_NODES, DEEP_NODES, COUNT, JUDGE_NODES, SEED, BOOT, CAP,
                             ROOT, STOCKFISH, OPTIONS, hash_file, evaluate, start, send, read,
                             positions)

SOURCE = ROOT/"runs/horizon/matched-quality.json"
OUT = ROOT/"runs/single/quality.json"
EXE = ROOT/"engine/jepa-single.exe"
MODEL = ROOT/"models/single/named712.nnue"
TRIPLE = ROOT/"models/single/three712.nnue"
LIMITS = {BASE_NODES:"", DEEP_NODES:"_deep"}
CONFIG = {
    "off": (MODEL, "tuned"),
    "fixed": (MODEL, "fixedsix"),
    "single": (MODEL, "foresight"),
    "three": (TRIPLE, "foresight"),
}


def horizon(board):
    moves=list(board.legal_moves)
    captures=sum(board.is_capture(m) for m in moves)
    if board.is_check() or any(m.promotion for m in moves) or captures>=4:
        return 4
    return 8 if captures<=1 else 6


def search(engine,board,key,budget):
    send(engine,"ucinewgame")
    send(engine,"position fen "+board.fen())
    send(engine,"isready")
    assert read(engine)=="readyok"
    fields=meta=None
    began=perf_counter_ns()
    send(engine,f"go nodes {budget}")
    while True:
        line=read(engine)
        if line.startswith("info depth "):
            fields=line.split()
        if line.startswith("info string jepa "):
            meta=json.loads(line.removeprefix("info string jepa "))
        if line.startswith("bestmove "):
            elapsed=perf_counter_ns()-began
            move=line.split()[1]
            break
    assert fields and meta and meta["mode"]==CONFIG[key][1]
    assert chess.Move.from_uci(move) in board.legal_moves
    result={k:int(fields[fields.index(k)+1]) for k in ("nodes","depth","time")}
    assert 0<result["nodes"]<=budget
    calls=meta["predictions"]
    assert calls==(0 if key=="off" else board.legal_moves.count())
    h=meta["horizon"] if calls else None
    if calls:
        assert h==(6 if key=="fixed" else horizon(board)), (key,h,board.fen())
    return dict(move=move,nodes=result["nodes"],depth=result["depth"],uci_ms=result["time"],
                wall_ms=elapsed/1e6,calls=calls,horizon=h,bias_cp=meta.get("forecastBiasCp"))


def loss(row,move):
    best,judge=row["best"],row["judge"]
    match=move==best["move"]
    score=judge[move]["cp"]
    return dict(match=match,forced_cp=score,
                loss_cp=0 if match else max(0,min(CAP,best["cp"]-score)),
                forced_loss_cp=max(0,min(CAP,judge[best["move"]]["cp"]-score)))


def task(row,index,players,sf):
    board=chess.Board(row["fen"])
    assert board.is_valid() and not board.is_game_over()
    configs=[(k,b) for b in LIMITS for k in players]
    offset=index%len(configs)
    new={}
    for k,b in configs[offset:]+configs[:offset]:
        a=search(players[k],board,k,b)
        tail=LIMITS[b]
        if k=="off":
            reference=row["players"]["named"+tail]
            assert all(a[f]==reference[f] for f in ("move","nodes","depth")), (index,a,reference)
        new[k+tail]=a
    for move in sorted({a["move"] for a in new.values()}-row["judge"].keys()):
        row["judge"][move]=evaluate(sf,board,JUDGE_NODES,chess.Move.from_uci(move))
    for a in new.values():
        a.update(loss(row,a["move"]))
    row["players"].update(new)


def summarize(rows):
    assert len(rows)==COUNT==len({r["source"] for r in rows})
    draws=np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    means,diffs={},[]
    for budget,tail in LIMITS.items():
        players={}
        for k in ["named","classic48",*CONFIG]:
            name=k+tail
            data=[r["players"][name] for r in rows]
            for row,a in zip(rows,data):
                assert all(a[key]==v for key,v in loss(row,a["move"]).items())
            values=players[name]={key:np.asarray([a[key] for a in data]) for key in data[0]}
            m=means[name]=dict(budget=budget,match_pct=round(float(values["match"].mean()*100),5),
                               active_count=int((values["calls"]>0).sum()))
            for label,field in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),
                                ("mean_depth","depth"),("mean_nodes","nodes"),
                                ("mean_wall_ms","wall_ms"),("mean_uci_ms","uci_ms"),("mean_calls","calls")):
                m[label]=round(float(values[field].mean()),5)
                m[label+"_95"]=ci(values[field])
            if m["active_count"]:
                assert m["active_count"]==COUNT
                m["forecast_horizons"]=dict(sorted(Counter(str(a["horizon"]) for a in data).items()))
                m["mean_horizon"]=round(float(values["horizon"].mean()),5)
                m["calls_weighted_horizon"]=round(float(np.average(values["horizon"],weights=values["calls"])),5)
            print(name,m["acpl"],m["mean_depth"],m["mean_wall_ms"],m.get("mean_horizon"),flush=True)
        for left,right in combinations(players,2):
            a,b=players[left],players[right]
            changed=a["move"]!=b["move"]
            improvement=a["loss_cp"]-b["loss_cp"]
            forced=b["forced_cp"]-a["forced_cp"]
            assert not improvement[~changed].any() and not forced[~changed].any()
            wall=b["wall_ms"]-a["wall_ms"]
            diffs.append(dict(earlier=left,later=right,changed=int(changed.sum()),
                acpl_saved=round(float(improvement.mean()),5),acpl_saved_95=ci(improvement),
                forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=ci(forced),
                forced_better_10cp=int((forced>=10).sum()),forced_worse_10cp=int((forced<=-10).sum()),
                wall_ms_added=round(float(wall.mean()),5),wall_ms_added_95=ci(wall)))
        for f in ("move","depth","nodes"):
            assert np.array_equal(players["off"+tail][f],players["named"+tail][f])
        assert np.array_equal(players["three"+tail]["horizon"],players["single"+tail]["horizon"])
        assert np.array_equal(players["three"+tail]["calls"],players["single"+tail]["calls"])
    return means,diffs


def run(jobs):
    saved=json.loads(SOURCE.read_bytes())
    assert saved["analysis_sha256"]==hash_file(ROOT/"bench/horizon_matched.py")
    assert saved["judge_nodes"]==JUDGE_NODES and saved["judge_options"]==OPTIONS and saved["cap"]==CAP
    assert saved["bootstrap"]["seed"]==SEED and saved["bootstrap"]["draws"]==BOOT
    assert saved["positions"]==COUNT and saved["source_games"]==COUNT
    assert all(hash_file(ROOT/k)==v for k,v in saved["sha256"].items())
    rows=saved["boards"]
    assert all(all(r[k]==v for k,v in x.items()) for r,x in zip(rows,positions()[0],strict=True))
    assert saved["judge_searches"]==sum(1+len(r["judge"]) for r in rows)
    meta=MODEL.with_name("training.json")
    trained=json.loads(meta.read_bytes())
    assert trained["training_games"]==48000 and trained["horizons"]==[4,6,8]
    files=[Path(__file__),ROOT/"bench/horizon_quality.py",ROOT/"bench/speed.py",ROOT/"bench/acpl.py",SOURCE,EXE,meta]
    for net,num in [(MODEL,91912),(TRIPLE,3*91912)]:
        assert net.read_bytes()==(ROOT/"models/named/named712.nnue").read_bytes()
        pred=net.with_suffix(".nnue.pred")
        assert pred.stat().st_size==num*4
        assert trained["files"][net.stem]["pred_sha256"]==hash_file(pred)
        files.extend((net,pred))
    hashes=saved["sha256"].copy()
    hashes.update({p.relative_to(ROOT).as_posix():hash_file(p) for p in files})
    ready=SimpleQueue()
    began=monotonic()
    with ExitStack() as stack:
        for _ in range(jobs):
            players={name:start(stack,EXE,path,mode,16) for name,(path,mode) in CONFIG.items()}
            sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"]=="Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((players,sf))
        def one(item):
            i,row=item
            worker=ready.get()
            try:
                task(row,i,*worker)
            finally:
                ready.put(worker)
        with ThreadPoolExecutor(jobs) as pool:
            for i,_ in enumerate(pool.map(one,enumerate(rows)),1):
                if i%50==0 or i==1:
                    print(i,round(monotonic()-began,1),"seconds",flush=True)
    assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
    means,summary=summarize(rows)
    for k in ("named","classic48","named_deep","classic48_deep"):
        assert means[k]["acpl"]==saved["full"]["means"][k]["acpl"]
    result={key:saved[key] for key in ("positions","source_games","sample","judge","judge_nodes",
                                       "judge_options","cap","bootstrap","method","boards")}
    result.update(sha256=hashes,jobs=jobs,threads_per_engine=1,player_hash_mb=16,
        base=SOURCE.relative_to(ROOT).as_posix(),reused_judge_searches=saved["judge_searches"],
        judge_searches=sum(1+len(r["judge"]) for r in rows),
        engines={k:[EXE.relative_to(ROOT).as_posix(),p.relative_to(ROOT).as_posix(),m] for k,(p,m) in CONFIG.items()},
        notes="Reused named and classic48 measurements from earlier sessions. Off reproduces named in the current binary. Timings vary under shared host load. Mean horizon weights each board equally. Off excludes display-only predictions. One legal root child per forecast call. Fixed and adaptive single use identical weights. Three and adaptive single use identical horizons.",
        means=means,summary=summary)
    for k in ("named","classic48"):
        result["engines"][k]=saved["engines"][k]
    OUT.parent.mkdir(exist_ok=True,parents=True)
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(OUT)
    print("Stockfish searches",result["judge_searches"],"including",saved["judge_searches"],"reused")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--jobs",type=int,choices=range(1,5),default=4)
    run(cli.parse_args().jobs)
