"""At most one quiet root move may regain one ply of ordinary late-move reduction."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
import os
from pathlib import Path
from time import perf_counter_ns

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import chess.engine
import numpy as np

from live384_quality import (ROOT, OUT as SOURCE, BOOT, SEED, COUNT, CAP, JUDGE_NODES,
    OPTIONS, STOCKFISH, hash_file, evaluate, start, loss, BUDGET, BASE, SHARED)
from single_quality import send, read, horizon

EXE = ROOT/"engine/jepa-protect384.exe"
OUT = SOURCE.with_name("protect384_quality.json")
MODES = {"off":"tuned", "current":"current", "protect":"protect"}
JOBS = 2


def query(engine, b, key):
    send(engine,"ucinewgame")
    send(engine,"position fen "+b.fen())
    send(engine,"isready")
    assert read(engine)=="readyok"
    t = perf_counter_ns()
    send(engine,f"go nodes {BUDGET}")
    info = meta = None
    while True:
        line = read(engine)
        if line.startswith("info depth "):
            info = line.split()
        elif line.startswith("info string jepa "):
            meta = json.loads(line.removeprefix("info string jepa "))
        elif line.startswith("bestmove "):
            wall = (perf_counter_ns()-t)/1e6
            move = line.split()[1]
            break
    assert info and meta and meta["mode"] == MODES[key] and chess.Move.from_uci(move) in b.legal_moves
    nodes,depth,ms = [int(info[info.index(f)+1]) for f in ("nodes","depth","time")]
    assert nodes == BUDGET and "forecastBiasCp" not in meta and "forecastDeltaCp" not in meta
    quiet = {m.uci() for m in b.legal_moves if not m.promotion and not b.is_capture(m)}
    assert meta["predictions"] == (len(quiet) if key=="protect" else 0)
    assert meta["ranked"] == (len(quiet) if key!="off" else 0)
    assert meta.get("horizon") == (horizon(b) if key=="protect" else None)
    if meta["ranked"]:
        assert meta["nominee"] in quiet
    else:
        assert not meta["protections"] and "nominee" not in meta
    if meta["protections"]:
        assert meta["firstDepth"] >= 3 and not b.is_check() and not b.gives_check(chess.Move.from_uci(meta["nominee"]))
    return dict(move=move,nodes=nodes,depth=depth,uci_ms=ms,wall_ms=wall,calls=meta["predictions"],
        horizon=meta.get("horizon"),blend_cp=meta["blendCp"],ranked=meta["ranked"],
        nominee=meta.get("nominee"),rank_cp=meta.get("rankCp"),protections=meta["protections"],
        first_depth=meta["firstDepth"])


def same(a,b):
    return all(a[k]==b[k] for k in ("move","nodes","depth","blend_cp"))


def worker(rows,index,off):
    with ExitStack() as stack:
        keys = ["off"] if off else ["current","protect"]
        engines = {k:start(stack,EXE,SHARED,MODES[k],16) for k in keys}
        if not off:
            sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=90))
            assert sf.id["name"] == "Stockfish 19"
            sf.configure(OPTIONS)
        for j,row in enumerate(rows[index::JOBS]):
            b = chess.Board(row["fen"])
            if off:
                a = query(engines["off"],b,"off")
                assert same(a,row["players"]["off"]), (row["fen"],a,row["players"]["off"])
                row["players"] = {"off":a}
                a.update(loss(row,a["move"]))
                continue
            players = row["players"]
            for k in (keys if (index+j)%2 else keys[::-1]):
                a = players[k] = query(engines[k],b,k)
                assert a["blend_cp"] == players["off"]["blend_cp"]
                if not a["protections"]:
                    assert same(a,players["off"])
            if players["protect"]["nominee"] == players["current"]["nominee"]:
                assert same(players["protect"],players["current"])
            for m in sorted({a["move"] for a in players.values()} - row["judge"].keys()):
                row["judge"][m] = evaluate(sf,b,JUDGE_NODES,chess.Move.from_uci(m))
            for k in keys:
                players[k].update(loss(row,players[k]["move"]))


def summarize(rows):
    draws = np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    means,players,pairs = {},{},[]
    for k in MODES:
        data = [r["players"][k] for r in rows]
        for row,a in zip(rows,data):
            assert all(a[f] == v for f,v in loss(row,a["move"]).items())
        x = players[k] = {f:np.asarray([a[f] for a in data]) for f in data[0]}
        m = means[k] = dict(match_pct=round(float(x["match"].mean()*100),5),
            positions_ranked=int((x["ranked"]>0).sum()),positions_protected=int((x["protections"]>0).sum()),
            protections=int(x["protections"].sum()),forecasts=int(x["calls"].sum()),
            nominees_chosen=int((x["nominee"]==x["move"]).sum()))
        for label,f in (("acpl","loss_cp"),("forced_acpl","forced_loss_cp"),("mean_depth","depth"),
                        ("mean_nodes","nodes"),("mean_uci_ms","uci_ms"),("mean_wall_ms","wall_ms"),
                        ("mean_calls","calls"),("mean_protections","protections")):
            m[label] = round(float(x[f].mean()),5)
            m[label+"_95"] = ci(x[f])
        if k=="protect":
            m["mean_horizon"]=float(x["horizon"].mean())
        print(k,m["acpl"],m["match_pct"],m["positions_protected"],m["protections"],flush=True)
    for a,b in combinations(players,2):
        x,y = players[a],players[b]
        d = x["loss_cp"]-y["loss_cp"]
        changed = x["move"]!=y["move"]
        forced = y["forced_cp"]-x["forced_cp"]
        assert not d[~changed].any() and not forced[~changed].any()
        pairs.append(dict(earlier=a,later=b,changed=int(changed.sum()),
            different_nominees=int((x["nominee"]!=y["nominee"]).sum()),
            acpl_saved=round(float(d.mean()),5),acpl_saved_95=ci(d),
            depth_added=round(float((y["depth"]-x["depth"]).mean()),5),
            forced_cp_gain=round(float(forced.mean()),5),forced_cp_gain_95=ci(forced),
            forced_better_10cp=int((forced>=10).sum()),forced_worse_10cp=int((forced<=-10).sum())))
    return means,pairs


def main():
    src = json.loads(SOURCE.read_bytes())
    assert src["analysis_sha256"] == hash_file(ROOT/"bench/live384_quality.py")
    assert all(hash_file(ROOT/k)==v for k,v in src["sha256"].items())
    assert src["judge_options"]==OPTIONS and src["cap"]==CAP
    assert src["judge_nodes"]==JUDGE_NODES==60000 and src["budget"]==BUDGET==16000
    assert src["bootstrap"]["seed"]==SEED and src["bootstrap"]["draws"]==BOOT
    rows = src["boards"]
    assert len(rows)==COUNT==500==len({r["source"] for r in rows})
    assert src["judge_searches"]==sum(1+len(r["judge"]) for r in rows)
    assert SHARED.read_bytes()==BASE.read_bytes()
    files = [SOURCE,EXE,SHARED,SHARED.with_suffix(".nnue.pred"),STOCKFISH,ROOT/"bench/live384_quality.py",
             ROOT/"engine/protect384.py",ROOT/"engine/main.cpp",ROOT/"engine/search.hpp",ROOT/"engine/nnue.hpp"]
    rel = lambda p:p.relative_to(ROOT).as_posix()
    hashes = {rel(p):hash_file(p) for p in files}
    with ThreadPoolExecutor(JOBS) as pool:
        list(pool.map(lambda i:worker(rows,i,True),range(JOBS)))
        print("500/500 off parity, starting both controls",flush=True)
        list(pool.map(lambda i:worker(rows,i,False),range(JOBS)))
    assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
    means,pairs = summarize(rows)
    assert means["off"]["acpl"] == src["means"]["off"]["acpl"]
    result = dict(analysis_sha256=hash_file(Path(__file__)),sha256=hashes,positions=COUNT,jobs=JOBS,
        budget=BUDGET,threads_per_engine=1,player_hash_mb=16,judge="Stockfish 19",judge_options=OPTIONS,
        judge_nodes=JUDGE_NODES,cap=CAP,bootstrap=src["bootstrap"],
        engines={k:[rel(EXE),rel(SHARED),m] for k,m in MODES.items()},off_parity=COUNT,
        reused_judge_searches=src["judge_searches"],judge_searches=sum(1+len(r["judge"]) for r in rows),
        method=src["method"],means=means,summary=pairs,boards=rows,
        notes="The isolated tuned build first reproduced all 500 prior moves, depths, nodes and root blends. "
              "Then the two treatments alternated within each worker. Each nominates a single best legal "
              "non-capture, non-promotion by the mover's neural score either immediately after that move "
              "or a shared 4/6/8-ply forecast from that child. First generated wins a tie. For that move "
              "alone, restore one ply each time ordinary late-move reduction would apply at root. No "
              "fallback, ordering bonus or value correction. The off timings are from a separate phase. "
              "Individual paired intervals are unadjusted for multiple comparisons. This does not measure Elo.")
    OUT.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
