"""Add 48k classic to the fixed-board study without modifying its original judgments."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
from queue import SimpleQueue

import chess
import chess.engine
import numpy as np

from horizon_classic import (ROOT, SAVE, GRID_COUNT, SEED, BOOT, CAP, OPTIONS, JUDGE_NODES,
                             STOCKFISH, hash_file, start, search, evaluate)

OUT = SAVE.with_name("matched-quality.json")
DIR = ROOT/"models/classic48"
EXE, NET, PRED, META = (
    DIR/"JEPAfish-v1.exe", DIR/"JEPAfish-v1.nnue", DIR/"JEPAfish-v1.nnue.pred", DIR/"classic48.json")


def extend(table,rows):
    n = len(rows)
    assert table["positions"] == n == len({r["source"] for r in rows})
    draws = np.random.default_rng(SEED).integers(n,size=(BOOT,n))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    for name,budget in (("classic48",45000),("classic48_deep",60000)):
        data = [r["players"][name] for r in rows]
        x = {k:np.array([a[k] for a in data]) for k in data[0]}
        stats = dict(budget=budget,match_pct=round(100*float(x["match"].mean()),5),
                     active_count=int((x["calls"]>0).sum()),forecast_horizons=dict(Counter(a["horizon"] for a in data)))
        for label,key in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),("mean_depth","depth"),
                          ("mean_nodes","nodes"),("mean_uci_ms","uci_ms"),("mean_wall_ms","wall_ms"),
                          ("mean_calls","calls")):
            stats[label] = round(float(x[key].mean()),5)
            stats[label+"_95"] = ci(x[key])
        print(n,name,stats,flush=True)
        for opponent,m in table["means"].items():
            if m["budget"] != budget:
                continue
            other = [r["players"][opponent] for r in rows]
            changed = x["move"] != [a["move"] for a in other]
            diff = x["loss_cp"] - [a["loss_cp"] for a in other]
            gain = np.array([a["forced_cp"] for a in other]) - x["forced_cp"]
            assert not diff[~changed].any() and not gain[~changed].any()
            entry = dict(earlier=name,later=opponent,changed=int(changed.sum()),
                         acpl_saved=round(float(diff.mean()),5),acpl_saved_95=ci(diff),
                         forced_cp_gain=round(float(gain.mean()),5),forced_cp_gain_95=ci(gain))
            table["summary"].append(entry)
            print(opponent,entry["changed"],entry["acpl_saved"],entry["acpl_saved_95"])
        table["means"][name]=stats


def run(jobs):
    meta = json.loads(META.read_bytes())
    assert meta["evaluator"]["training_games"]==48000 and set(meta["horizons"])=={"4","6","8"}
    assert all(meta["sha256"][p.name]==hash_file(p) for p in (NET,PRED,EXE))
    assert hash_file(EXE)==hash_file(ROOT/"release/JEPAfish-v1/JEPAfish-v1.exe")
    base = json.loads(SAVE.read_bytes())
    assert base["judge_nodes"]==JUDGE_NODES and base["judge_options"]==OPTIONS and base["cap"]==CAP
    assert base["bootstrap"]["seed"]==SEED and base["bootstrap"]["draws"]==BOOT
    assert base["positions"] == 500 and base["grid_positions"]==GRID_COUNT
    assert base["analysis_sha256"]==hash_file(ROOT/"bench/horizon_classic.py")
    files = (EXE,NET,PRED,META,SAVE,Path(__file__))
    hashes = base["sha256"]
    hashes.update({p.relative_to(ROOT).as_posix():hash_file(p) for p in files})
    assert all(hash_file(ROOT/p)==h for p,h in hashes.items())
    ready=SimpleQueue()
    with ExitStack() as stack:
        for _ in range(jobs):
            engine=start(stack,EXE,NET,"foresight",16)
            sf=stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"]=="Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((engine,sf))

        def one(item):
            i,r=item
            board=chess.Board(r["fen"])
            best=r["best"]
            worker=ready.get()
            try:
                engine,sf=worker
                for budget in ((60000,45000) if i%2 else (45000,60000)):
                    name="classic48" if budget==45000 else "classic48_deep"
                    a=search(engine,board,"classic",budget)
                    assert 0<a["nodes"]<=budget and a["calls"]==board.legal_moves.count()
                    assert a["horizon"]==r["players"]["classic"]["horizon"]
                    move=a["move"]
                    if move not in r["judge"]:
                        r["judge"][move]=evaluate(sf,board,JUDGE_NODES,chess.Move.from_uci(move))
                    a["match"]=move==best["move"]
                    a["forced_cp"]=r["judge"][move]["cp"]
                    a["loss_cp"]=0 if a["match"] else max(0,min(CAP,best["cp"]-a["forced_cp"]))
                    a["forced_loss_cp"]=max(0,min(CAP,r["judge"][best["move"]]["cp"]-a["forced_cp"]))
                    r["players"][name]=a
            finally:
                ready.put(worker)
        with ThreadPoolExecutor(jobs) as pool:
            for count,_ in enumerate(pool.map(one,enumerate(base["boards"])),1):
                if count%100==0:
                    print(count,"/ 500",flush=True)
    assert all(hash_file(ROOT/p)==h for p,h in hashes.items())
    extend(base["full"],base["boards"])
    extend(base["grid_subset"],base["boards"][:GRID_COUNT])
    base.update(base=SAVE.relative_to(ROOT).as_posix(),jobs=jobs,reused_judge_searches=base["judge_searches"],
                judge_searches=sum(1+len(r["judge"]) for r in base["boards"]),
                analysis_sha256=hash_file(Path(__file__)))
    base["engines"]["classic48"]=[p.relative_to(ROOT).as_posix() for p in (EXE,NET)]+["foresight"]
    base["notes"]+=" Classic48 uses the same executable as classic with a 48,000-game evaluator and its own 4/6/8 forecast weights. Shared judgments are reused. Positive acpl_saved favors the later engine. Timing was measured in separate sessions."
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(base,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(OUT)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs",type=int,choices=range(1,5),default=4)
    run(cli.parse_args().jobs)
