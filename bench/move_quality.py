"""Test which decisions change and whether a deeper, independent judge prefers them."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
from itertools import islice
import json
from pathlib import Path
from queue import Queue
import random
import time

import chess
import chess.engine
import numpy as np

from acpl import OPTIONS, ROOT, STOCKFISH, evaluate, hash_file
from common import ANNOTATION, BOOKS, sample
from influence import query
from speed import start

N = 3000
LABELS = ("baseline","trained","forecast")
MODELS = ("million-baseline.nnue","million-jepa.nnue","JEPAfish-v1.nnue")
MODES = ("tuned","tuned","foresight")
EXE = ROOT / "engine/jepa.exe"
OUTPUT = ROOT / "bench/move_quality.json"
WORK = ROOT / "runs/move-quality"
SAMPLE = WORK / "sample.json"
BUDGET = 60000
DEEP = 240000
MARGIN = 10


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, separators=(",",":"), allow_nan=False)+"\n", encoding="utf8")
    tmp.replace(path)


def select():
    """Choose up to one board per stage per source game, independent of player or judge choices."""
    omitted = {row["source"] for row in sample()[0]}
    for name in (*BOOKS, "retest100", "confirmation50"):
        for line in (ROOT / f"bench/{name}.txt").read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("H"):
                omitted.add(line.split()[0])
    seen, rows = set(), []
    rng = random.Random(1303)
    with (ROOT / "data/lines.txt").open(encoding="utf8") as f:
        for ix, line in enumerate(islice(f,2000),1):
            source = f"H{ix:04}"
            if source in omitted:
                continue
            board = chess.Board()
            groups = defaultdict(list)
            for number, black, san, raw in ANNOTATION.findall(line):
                if board.fullmove_number != int(number) or board.turn == bool(black):
                    break
                try:
                    board.push_san(san)
                except ValueError:
                    break
                ply = board.ply()
                if ply < 12 or "#" in raw or abs(float(raw)) > 3:
                    continue
                if board.legal_moves.count() < 2 or board.is_game_over(claim_draw=False) or board.is_repetition(3) or board.is_fifty_moves():
                    continue
                fen = board.fen()
                key = tuple(fen.split()[:4])
                if key in seen:
                    continue
                groups[0 if ply<=24 else 1 if ply<=60 else 2].append((ply,fen,key))
            for options in groups.values():
                ply,fen,key = rng.choice(options)
                if key not in seen:
                    rows.append(dict(source=source,ply=ply,fen=fen))
                    seen.add(key)
    rng.shuffle(rows)
    save(SAMPLE,rows[:N])
    print("Saved",min(N,len(rows)),"of",len(rows),"positions",flush=True)


def summary(records, left, right, deep=False):
    """Positive differences favor right. Shared decisions contribute exactly zero."""
    values = defaultdict(list)
    for row in records:
        a,b = row["moves"][left], row["moves"][right]
        if a == b:
            values[row["source"]].append((0,0))
        else:
            scores = row["deep" if deep else "judge"]
            values[row["source"]].append((1,scores[b]["cp"]-scores[a]["cp"]))
    totals = []
    for group in values.values():
        changes,cp = np.array(group).T
        totals.append([len(cp), int(changes.sum()), int(cp.sum()), int((cp>=MARGIN).sum()), int((cp<=-MARGIN).sum())])
    totals = np.asarray(totals)
    rng = np.random.default_rng(1303)
    samples = []
    for _ in range(50):
        t = totals[rng.integers(len(totals), size=(100,len(totals)))].sum(axis=1)
        samples.extend(t[:,2]/t[:,0])
    boards,changes,total,better,worse = totals.sum(axis=0).tolist()
    assert boards == len(records)
    return dict(earlier=LABELS[left],later=LABELS[right],changed=changes,better=better,worse=worse,
                close=changes-better-worse,mean_cp=total/boards,mean_among_changes=total/changes if changes else 0,
                interval_cp=np.quantile(samples,[.025,.975]).tolist(),nodes=DEEP if deep else BUDGET)


def run(jobs):
    files = [ROOT / "models"/m for m in MODELS]
    assert files[1].read_bytes() == files[2].read_bytes()
    assets = [EXE,STOCKFISH,*files,Path(str(files[2])+".pred"),SAMPLE,Path(__file__)]
    hashes = {p.name:hash_file(p) for p in assets}
    stamp = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()[:16]
    cache = WORK / stamp
    cache.mkdir(exist_ok=True)
    positions = json.loads(SAMPLE.read_bytes())
    assert len({tuple(p["fen"].split()[:4]) for p in positions}) == len(positions)
    ready = Queue()
    with ExitStack() as stack:
        for _ in range(jobs):
            players = [start(stack,EXE,p,m,16) for p,m in zip(files,MODES)]
            sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent),timeout=60))
            assert sf.id["name"] == "Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((players,sf))

        def one(item):
            i,p = item
            path = cache / f"{i}.json"
            if path.exists():
                saved = json.loads(path.read_bytes())
                assert all(saved[k]==v for k,v in p.items())
                return saved
            board = chess.Board(p["fen"])
            # Use exactly the same board without preceding repetition history for all players and the judge.
            players,sf = ready.get()
            try:
                outcomes = [query(proc,board,m,False) for proc,m in zip(players,MODES)]
                moves = [o["move"] for o in outcomes]
                r = dict(**p,moves=moves,depths=[o["depth"] for o in outcomes],
                         nodes=[o["nodes"] for o in outcomes],bonus=outcomes[2]["forecastBiasCp"])
                if len(set(moves))>1:
                    r["judge"] = {m:evaluate(sf,board,BUDGET,chess.Move.from_uci(m)) for m in sorted(set(moves))}
                if moves[1]!=moves[2]:
                    r["deep"] = {m:evaluate(sf,board,DEEP,chess.Move.from_uci(m)) for m in moves[1:]}
                save(path,r)
                return r
            finally:
                ready.put((players,sf))

        began = time.monotonic()
        rows = []
        with ThreadPoolExecutor(jobs) as pool:
            for r in pool.map(one,enumerate(positions)):
                rows.append(r)
                if len(rows)%100 == 0:
                    print(len(rows),"/",len(positions),round(time.monotonic()-began,1),"seconds",flush=True)
    stats = [summary(rows,a,b) for a,b in ((0,1),(1,2),(0,2))]
    stats.append(summary(rows,1,2,True))
    data = dict(players=LABELS,sha256=hashes,positions=len(rows),source_games=len({r["source"] for r in rows}),
                player_nodes=8000,threshold=MARGIN,cap=1000,openings_seed=1303,summary=stats,boards=rows)
    save(OUTPUT,data)
    print(json.dumps(stats))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare",action="store_true")
    cli.add_argument("--jobs",type=int,default=2)
    args = cli.parse_args()
    WORK.mkdir(exist_ok=True)
    if args.prepare or not SAMPLE.exists():
        select()
    if not args.prepare:
        run(args.jobs)
