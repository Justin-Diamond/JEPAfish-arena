"""Cross-check both sides of the browser inspector against Python/NumPy."""
import json
from pathlib import Path
import random
import subprocess
import sys

import chess
import numpy as np

from ten_inspect import ROOT, encode, extra
from nq_targets import reference


def examples():
    yield chess.Board("4k3/8/3N4/2P5/8/8/1Q1Q4/3K4 b - - 0 1")
    yield chess.Board("r1r1r1r1/1r1r1r1k/8/8/8/PPPPPPP1/8/7K w - - 0 1")
    yield chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2")
    yield chess.Board("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    rng = random.Random(52012)
    for _ in range(10):
        board = chess.Board()
        for _ in range(100):
            yield board.copy(stack=False)
            if board.is_game_over():
                break
            board.push(rng.choice(list(board.legal_moves)))


def expected(board, table):
    ids, labels = encode(board)
    white = np.array([i for i in ids if i < 768])
    views = np.stack((white, ((white + 384) % 768) ^ 56))
    z = np.clip(table[views].sum(axis=1) + table[-1], 0, 1)
    pred = z[:, [256,257,258,259,250,251,252,253,254,255,248,249]].T.copy()
    pred[[4,7]] = np.maximum(pred[[4,7]] - .25, 0)
    pred *= np.array([40,100,100,100,1/.12,8,8,1/.12,1,2,100,100])[:,None]
    rules = list(np.array(labels).reshape(4,2) * np.array([40,100,100,100])[:,None])
    sides = []
    for color in (chess.WHITE, chess.BLACK):
        pieces = reference(board, color)
        sides.append(extra(board,color) + [100*min(1,pieces["knight_center"]/6),
                                            100*min(1,pieces["queen_mobility"]/27)])
    rules.extend(np.array(sides).T)
    return np.stack((pred, rules),axis=1)


def verify(model):
    boards = list(examples())
    table = np.fromfile(model, dtype="<f4", count=769*260).reshape(769,260).astype(float)
    src = """
      import {readFileSync} from 'node:fs';
      import {evaluateDozen} from './dozen.js';
      const bytes = readFileSync(process.argv[1]);
      const weights = new Float32Array(bytes.buffer, bytes.byteOffset, bytes.length/4);
      const rows = JSON.parse(readFileSync(0,'utf8')).map(fen =>
        evaluateDozen(fen,weights).map(({model,rule}) => [model,rule]));
      console.log(JSON.stringify(rows));
    """
    payload = json.dumps([b.fen() for b in boards])
    raw = subprocess.check_output(["node","--input-type=module","-e",src,str(model)],
                                  input=payload, text=True, cwd=ROOT)
    truth = np.array([expected(b,table) for b in boards])
    actual = np.array(json.loads(raw))
    np.testing.assert_allclose(actual,truth,rtol=0,atol=1e-7)
    print(f"{model.name}: {len(boards)} boards, {truth.size} values. "
          f"Max absolute error {np.abs(actual-truth).max():.3g}.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/"public/dozen.nnue")
