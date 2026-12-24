"""Verify raw Minnow games and fit a separate, CCI-aligned comparison only when complete."""
import argparse
import gzip
import io
from pathlib import Path
import tempfile
import json
import chess.pgn
import numpy as np
import run
from minnow import DEST, MINNOW, ROOT, opponents, options, pairings
from publish_clocks import REPS, SEED

PUBLIC = ROOT / "public/minnow"


def metrics(raw):
    moves, nodes, visits, depth, depths = map(int, raw)
    return {"moves":moves, "nodes":round(nodes/visits, 2) if visits else None,
            "depth":round(depth/depths, 2) if depths else None}


def validate(path, book, stats=None):
    k, i, rev = map(int, path.stem.split("-"))
    if not (0 <= k < 35 and 1 <= i <= 50 and rev in (0,1)):
        raise ValueError(path)
    pair = pairings()[k]
    opening, start = book[i-1]
    reader = io.StringIO(path.read_text(encoding="utf8"))
    game = chess.pgn.read_game(reader)
    h = game.headers
    if (game.errors or chess.pgn.read_game(reader) or
            (h["White"], h["Black"]) != pair[::1-2*rev] or h["Opening"] != opening or
            h["TimeControl"] != "60+0.6" or int(h["Round"]) != 2*i-1+rev):
        raise ValueError(path)
    if stats is not None:
        import re
        for ply, node in enumerate(game.mainline()):
            if ply < start.ply():
                continue
            row = stats[k, (ply+rev)%2]
            row[0] += 1
            comment = " ".join(node.comments) if hasattr(node,"comments") else node.comment
            nodes = re.search(r", n=([0-9]+)", comment)
            depth = re.search(r"/([0-9]+)", comment)
            if nodes:
                row[1] += int(nodes[1])
                row[2] += 1
            if depth:
                row[3] += int(depth[1])
                row[4] += 1
    board = game.end().board()
    if board.move_stack[:start.ply()] != start.move_stack or board.ply()>300:
        raise ValueError(path)
    result, reason = run.termination(board, [], 300)
    if h["Termination"] == "time forfeit" and result == "*":
        result, reason = run.flag_result(board), "time forfeit"
    if (h["Result"],h["Termination"]) != (result,reason):
        raise ValueError((path,h["Result"],result,reason))
    points = {"1-0":2,"0-1":0,"1/2-1/2":1}[result]
    return k,opening,rev,2-points if rev else points


def fit(points, anchors):
    """Solve only the two newcomers' score equations, with one virtual draw each."""
    if points.shape[1] != 2 or len(anchors) != 17:
        raise ValueError("Expected two newcomers and 17 fixed opponents")
    scale = np.log(10) / 400
    target = (points + .5) * 18 / 1801
    ratings = np.full(points.shape, 2400., dtype=float)
    for _ in range(100):
        external = 1 / (1 + np.exp((anchors - ratings[:, :, None])*scale))
        direct = 1 / (1 + np.exp((ratings[:, ::-1] - ratings)*scale))
        residual = target - external.sum(axis=2) - direct
        if np.max(np.abs(residual)) < 1e-10:
            return ratings
        off = direct[:,0] * direct[:,1]
        diag = (external * (1-external)).sum(axis=2) + off[:,None]
        determinant = diag[:,0]*diag[:,1] - off**2
        step = (diag[:,::-1]*residual + off[:,None]*residual[:,::-1]) / (scale*determinant[:,None])
        ratings += np.clip(step,-300,300)
    raise ArithmeticError("Minnow fit did not converge")


def interval(vals):
    lo,hi = np.quantile(vals[1:], [.025,.975], method='inverted_cdf')
    return [round(float(x),2) for x in (vals[0],lo,hi)]


def publish(directory, audit=False):
    from minnow import FIELD
    import hashlib
    book = run.schedule(options(0))
    starts = [title for title,_ in book]
    field = json.loads(FIELD.read_bytes())
    anchors = {r["name"]:r["estimate"] for r in field["rows"] if r["name"] in opponents()}
    games = sorted(directory.glob("*.pgn"))
    if len(games) != 3500:
        raise ValueError(f"Need all 3500 games, found {len(games)}")
    scores = np.full((35,50,2),np.nan)
    stats = np.zeros((35,2,5), dtype=np.int64)
    pgn = []
    for path in games:
        k,opening,rev,points = validate(path,book,stats)
        scores[k,starts.index(opening),rev] = points/2
        pgn.append(path.read_text(encoding="utf8"))
    if not np.isfinite(scores).all():
        raise ValueError("Incomplete or duplicated pair")
    by_opening = np.zeros((50,2))
    total = np.zeros((2,3),dtype=int)
    matches = []
    samples = np.vstack([np.ones((1,50)),np.random.default_rng(SEED).multinomial(50,[.02]*50,REPS)])
    for (a,b),values in zip(pairings(),scores,strict=True):
        w,d,l = [int((values==x).sum()) for x in (1,.5,0)]
        by_opening[:,MINNOW.index(a)] += values.sum(axis=1)
        total[MINNOW.index(a)] += [w,d,l]
        if b in MINNOW:
            by_opening[:,MINNOW.index(b)] += 2-values.sum(axis=1)
            total[MINNOW.index(b)] += [l,d,w]
        dev, base = stats[len(matches)]
        matches.append(dict(devStats=metrics(dev), baseStats=metrics(base), player=a, opponent=b, w=w,d=d,l=l,score=interval(samples@values.sum(axis=1))))
    estimates = fit(samples@by_opening,np.array(list(anchors.values())))
    players = []
    for i,name in enumerate(MINNOW):
        w,d,l = map(int,total[i])
        if w+d+l != 1800:
            raise ValueError(name)
        overall = stats[0,i] + stats[1+i::2,0].sum(axis=0)
        players.append(dict(stats=metrics(overall),name=name,w=w,d=d,l=l,elo=interval(estimates[:,i])))
    summary = dict(players=players, matches=matches, fixed=anchors, games=len(games),
                   gap=interval(estimates[:,0]-estimates[:,1]), clock="60+0.6",
                   fieldSHA256=hashlib.sha256(FIELD.read_bytes()).hexdigest())
    if audit:
        if summary != json.loads((PUBLIC/"results.json").read_text()):
            raise ValueError("Statistics differ from the published results")
        print("Verified",len(games),"games and the published results")
        return
    (PUBLIC/"results.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    (PUBLIC/"games.pgn.gz").write_bytes(gzip.compress(''.join(pgn).encode(),mtime=0))
    print(players,summary['gap'])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true")
    if parser.parse_args().archive:
        with tempfile.TemporaryDirectory() as tmp:
            with gzip.open(PUBLIC/"games.pgn.gz","rt",encoding="utf8") as f:
                for body in f.read().split('[Event ')[1:]:
                    raw = "[Event " + body.strip()
                    headers = chess.pgn.read_headers(io.StringIO(raw))
                    k = int(headers["Event"].split()[1])-90000
                    j, rev = divmod(int(headers["Round"])-1, 2)
                    with (Path(tmp)/f"{k}-{j+1:02}-{rev}.pgn").open("x") as out:
                        out.write(raw+"\n\n")
            publish(Path(tmp), audit=True)
    else:
        publish(DEST/"event/games")
