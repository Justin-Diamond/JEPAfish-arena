"""Cross-check the one-ply JEPA policy against dense NumPy cross-correlations.

Run after ./engine/build-pure.ps1. An optional argument names a trained .jpp.
"""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import chess
import numpy as np

HERE = Path(__file__).resolve().parent
EXE = HERE / "jepa-pure.exe"
DEFAULT = HERE.parent / "models/conv-pilot/pure.jpp"
SHAPES = [(32, 12, 3, 3), (32,), (16, 32), (16,),
          (32, 16, 3, 3), (32,), (16, 32), (16,)]


def positions():
    for fen in (
        "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
        "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
        "4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 2",
        "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1",
        "4k3/8/8/8/8/8/p7/1R2K3 b - - 0 1",
        "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
        "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1",
        "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2",
    ):
        yield chess.Board(fen)
    r = random.Random(139)
    board = chess.Board()
    for _ in range(52):
        yield board.copy()
        board.push(r.choice(list(board.legal_moves)))


def dense(x, kernel, bias, weights, offset):
    padded = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)))
    patches = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(2, 3))
    a = np.einsum("bcryij,ocij->bory", patches, kernel, optimize=True)
    a = np.maximum(0, a + bias[None, :, None, None])
    return np.einsum("bcry,oc->bory", a, weights, optimize=True) + offset[None, :, None, None]


def distances(board, weights):
    turn = board.turn
    moves = sorted(m.uci() for m in board.legal_moves)
    x = np.zeros((1 + len(moves), 12, 8, 8))
    for j, move in enumerate([None] + moves):
        if move:
            board.push_uci(move)
        for square, piece in board.piece_map().items():
            rank, file = divmod(square if turn else square ^ 56, 8)
            plane = piece.piece_type - 1 + 6 * (piece.color != turn)
            x[j, plane, rank, file] = 1
        if move:
            board.pop()
    z = np.maximum(0, dense(x, *weights[:4]))
    target = z[:1] + dense(z[:1], *weights[4:])
    return dict(zip(moves, np.square(z[1:] - target).mean((1, 2, 3))))


def check(path):
    raw = path.read_bytes()
    assert raw[:8] == b"JPPURE01"
    fields = np.frombuffer(raw, dtype="<f4", offset=8).astype(np.float64)
    lengths = np.cumsum([np.prod(shape) for shape in SHAPES])
    assert lengths[-1] == len(fields) == 9184
    weights = [x.reshape(shape) for x, shape in zip(np.split(fields, lengths[:-1]), SHAPES)]
    commands = [f"setoption name EvalFile value {path.resolve()}"]
    boards = list(positions())
    for b in boards:
        commands.extend([f"position fen {b.fen()}", "policy", "go movetime 20"])
    commands.append("quit")
    proc = subprocess.run([str(EXE)], input="\n".join(commands)+"\n", text=True,
                          timeout=30, check=True, stdout=subprocess.PIPE)
    lines = iter(proc.stdout.splitlines())
    largest, count = 0, 0
    for board in boards:
        ref = distances(board, weights)
        answers = json.loads(next(lines).removeprefix("policy "))
        assert answers.keys() == ref.keys()
        if not ref:
            assert next(lines) == "bestmove 0000"
            continue
        count += len(ref)
        for move, mse in ref.items():
            err = abs(mse - answers[move])
            assert err <= 2e-5 * abs(mse) + 1e-10, (board.fen(), move, mse, answers[move])
            largest = max(largest, err)
        best = min(ref, key=ref.get)
        info = next(lines)
        assert info.startswith(f"info depth 1 nodes {len(ref)} time ") and info.endswith(" pv " + best)
        assert " cp " not in info and " mate " not in info
        assert next(lines) == "bestmove " + best
    assert next(lines, None) is None
    print(f"{path.name}: {len(boards)} boards, {count} legal scores, max absolute MSE error {largest:.3g}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder) / "test policy.jpp"
        for data in (np.zeros(9184), np.random.default_rng(234).normal(0, .12, 9184)):
            scratch.write_bytes(b"JPPURE01"+data.astype("<f4").tobytes())
            check(scratch)
    if len(sys.argv) > 1 or DEFAULT.exists():
        check(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
