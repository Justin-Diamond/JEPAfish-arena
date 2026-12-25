"""Reconstruct missing variations from archived node counts and native UCI executables."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import io
import json
from pathlib import Path
import re
import subprocess

import chess.pgn

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"


def positions(name):
    raw = gzip.decompress((PUBLIC / name / "games.pgn.gz").read_bytes()).decode()
    for text in raw.strip().split("[Event ")[1:]:
        if not re.search(r'\[(White|Black) "JEPA'+name+r'"\]', text):
            continue
        game = chess.pgn.read_game(io.StringIO("[Event " + text))
        assert not game.errors
        key = game.headers["Event"].split()[-1] + "-" + game.headers["Round"]
        side = int(game.headers["Black"] == "JEPA"+name)
        moves, reports = [], {}
        for ply, node in enumerate(game.mainline()):
            moves.append(node.move.uci())
            if ply % 2 != side or not node.comment:
                continue
            score, depth, nodes, sel = re.search(r'(\S+)/(\d+) .*?n=(\d+), sd=(\d+)', node.comment).groups()
            reports[str(ply)] = [int(nodes), int(depth), int(sel), score]
        yield key, side, moves, reports


def run(binary, moves, reports):
    engine = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    def send(command):
        print(command, file=engine.stdin, flush=True)
    results = {}
    try:
        send("setoption name Hash value 16")
        send("ucinewgame")
        for idx, (nodes, *_rest) in reports.items():
            send("position startpos moves " + " ".join(moves[:int(idx)]))
            send("go nodes " + str(nodes))
            info = None
            for row in engine.stdout:
                if row.startswith("info depth "):
                    info = row.split()
                if row.startswith("bestmove "):
                    break
            if not info:
                raise RuntimeError(f"Missing search at ply {idx}")
            def get(key):
                return int(info[info.index(key)+1])
            score = "M"+str(get("mate")) if "mate" in info else "%+.2f" % (get("cp")/100)
            results[idx] = [[get("nodes"),get("depth"),get("seldepth"),score], info[info.index("pv")+1:]]
    finally:
        if engine.poll() is None:
            send("quit")
        engine.wait(timeout=10)
    return results


def recover(name, directory, job, calculate):
    key, side, moves, reports = job
    file = directory / (key + ".json")
    if not file.exists():
        if not calculate:
            raise FileNotFoundError(file)
        output = run(ROOT / "runs" / "minnow" / ("JEPA"+name), moves, reports)
        file.with_suffix(".tmp").write_text(json.dumps(output))
        file.with_suffix(".tmp").replace(file)
    actual = json.loads(file.read_text())
    assert actual.keys() == reports.keys()
    return actual


def pack(name, directory, jobs, calculate, dest):
    batches = [json.loads(gzip.decompress((PUBLIC/name/f"search-{i}.bin").read_bytes())) for i in range(3)]
    stats = Counter()
    def process(job):
        return recover(name, directory, job, calculate)
    with ThreadPoolExecutor(jobs) as pool:
        data = list(positions(name))
        assert len(data) == 1800
        for (key, side, moves, reports), result in zip(data,pool.map(process,data)):
            entry = batches[(int(key.split("-")[0])%100+1)//12][key]
            assert entry["side"] == side
            assert len(entry["lines"]) == len(moves[side::2])
            flags = []
            board = chess.Board()
            for ply, move in enumerate(moves):
                if side == ply%2:
                    idx = str(ply)
                    matched = False
                    if idx in reports:
                        values,pv = result[idx]
                        matched = bool(pv and pv[0] == move and values == [*reports[idx][:3], reports[idx][3].replace("-0.00","+0.00")])
                        if matched:
                            check = board.copy(stack=False)
                            for token in pv:
                                check.push_uci(token)
                            entry["lines"][ply//2] = " ".join([str(values[1]),str(values[0]),*pv])
                        stats["matched" if matched else "unmatched"] += 1
                    else:
                        stats["no recorded budget"] += 1
                    flags.append("1" if matched else "0")
                board.push_uci(move)
            entry["matched"] = "".join(flags)
    print(name,stats,flush=True)
    for i, batch in enumerate(batches):
        raw = json.dumps(batch,separators=(",",":")).encode()
        (dest/name/f"search-{i}.bin").write_bytes(gzip.compress(raw,mtime=0))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory",type=Path,help="Per-game UCI logs in JSON format")
    ap.add_argument("--calculate",action="store_true",help="Run missing games from scratch (many CPU hours)")
    ap.add_argument("--jobs",type=int,default=1)
    ap.add_argument("--dest",type=Path,default=PUBLIC)
    args = ap.parse_args()
    args.directory.mkdir(parents=True,exist_ok=True)
    for name in ("minnow","guppy"):
        pack(name,args.directory,args.jobs,args.calculate,args.dest)
