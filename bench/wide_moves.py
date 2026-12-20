"""Clamp the contribution of a subset of channels in the native CNN value row."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from speed import ROOT, digest, openings, search, start

RUN = ROOT / "runs/wide"
EXE = ROOT / "engine/jepa-wide.exe"
MODEL = ROOT / "models/conv-wide/named.jpc"
BOOK = ROOT / "bench/combined.txt"
NODES = 1000


def modified(path, means, start_col, end_col):
    data = bytearray(MODEL.read_bytes())
    assert data[:8] == b"JPWIDE02" and len(data) == 852268
    words = np.frombuffer(data, dtype="<f4", offset=8)
    w = words[208160:208160+544]
    assert np.array_equal(words[208160+544:-9].reshape(8,544), np.eye(8,544,k=536))
    # The CNN computes scalar = bias + dot(weights, z). Remove the selected
    # products and restore their expected contribution in the scalar bias.
    coeff = w[start_col:end_col]
    words[-9] += coeff @ means[start_col-512:end_col-512]
    coeff.fill(0)
    path.write_bytes(data)
    return path


def play(path, boards):
    with ExitStack() as stack:
        player = start(stack, EXE, path, "blended", 16)
        result = []
        for _, board in boards:
            state = search(player, board, NODES, "blended", with_report=True)
            assert 0 < state["nodes"] <= NODES
            result.append({k:state[k] for k in ("bestmove","depth","nodes","score")}
                          | {"current":state["report"]["current"]})
        return result


def main():
    probe = json.loads((RUN/"named-probe.json").read_bytes())["models"]["named"]
    assert probe["sha256"] == digest(MODEL)
    means = np.asarray(probe["fit_mean_last32"], dtype=np.float32)
    assert means.shape == (32,) and np.isfinite(means).all()
    boards = openings(BOOK, 300, 701)
    assert len({tuple(board.fen().split()[:4]) for _, board in boards}) == 300
    groups = {"named8":(536,544), "free24":(512,536), "material":(536,538),
              "space":(538,540), "activity":(540,542), "king_safety":(542,544)}
    with TemporaryDirectory() as tmp:
        files = {"intact":MODEL}
        for name, cols in groups.items():
            files[name] = modified(Path(tmp)/(name+".jpc"), means, *cols)
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {k:pool.submit(play, v, boards) for k,v in files.items()}
            trials = {k:f.result() for k,f in jobs.items()}
        assert play(MODEL, boards[:10]) == trials["intact"][:10]
    rows = []
    for i,(label,board) in enumerate(boards):
        states = {k:t[i] for k,t in trials.items()}
        current = states["intact"]["current"]
        for state in states.values():
            assert state.pop("current") == current
        rows.append(dict(opening=label, fen=board.fen(), searches=states))
    changes = {k:sum(a["bestmove"]!=b["bestmove"] for a,b in zip(trials["intact"],trials[k]))
               for k in groups}
    report = dict(model_sha256=digest(MODEL), binary_sha256=digest(EXE),
                  book_sha256=digest(BOOK), nodes=NODES, hash_mb=16, positions=len(rows),
                  mode="blended", columns_start_stop=groups, changed_moves=changes,
                  method="Replace the indicated value terms by their training-sample means at every evaluation. "
                         "Keep the encoder, displayed concepts, other weights, rules and search fixed. "
                         "These overlapping effects are sensitive to this intervention and do not measure strength.",
                  examples=rows)
    (RUN/"moves.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(changes)


if __name__ == "__main__":
    main()
