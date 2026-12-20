"""Check native convolutional scores against dense NumPy, including both sides.

Run after ./engine/build.ps1 -Conv. Optional arguments select .jpc model files.
"""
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
EXE = HERE / "jepa-conv.exe"
DEFAULT = HERE.parent / "models/conv-pilot"


def boards():
    rng = random.Random(99)
    for _ in range(6):
        pos = chess.Board()
        for _ in range(66):
            yield pos.copy()
            if pos.is_game_over():
                break
            pos.push(rng.choice(list(pos.legal_moves)))


def reference(positions, fields):
    w1, b1, w2, b2, value, bias = np.split(fields, [3456, 3488, 4000, 4016, 5040])
    x = np.zeros((len(positions), 12, 10, 10))
    for j, board in enumerate(positions):
        for sq, piece in board.piece_map().items():
            rank, file = divmod(sq if board.turn else sq ^ 56, 8)
            plane = piece.piece_type - 1 + 6 * (piece.color != board.turn)
            x[j, plane, rank + 1, file + 1] = 1
    patches = np.lib.stride_tricks.sliding_window_view(x, (3, 3), axis=(2, 3))
    z = np.einsum("bcryij,ocij->bory", patches, w1.reshape(32, 12, 3, 3), optimize=True)
    z = np.maximum(0, z + b1[None, :, None, None])
    z = np.einsum("bcry,oc->bory", z, w2.reshape(16, 32), optimize=True)
    z = np.maximum(0, z + b2[None, :, None, None])
    return (z.reshape(-1, 1024) @ value + bias).clip(-200, 200) * 100


def check(path):
    data = path.read_bytes()
    assert data[:8] == b"JPCONV01"
    fields = np.frombuffer(data, dtype="<f4", offset=8).astype(np.float64)
    assert fields.size == 5041
    samples = list(boards())
    commands = [f"setoption name EvalFile value {path.resolve()}"]
    for b in samples:
        commands.extend([f"position fen {b.fen()}", "eval"])
    # 'position' serializes with the outstanding search, unlike 'quit'.
    commands.extend(["position startpos moves f2f3 e7e5 g2g4", "go nodes 4000",
                     "position startpos", "quit"])
    proc = subprocess.run([str(EXE)], input="\n".join(commands)+"\n", text=True,
                          check=True, timeout=30, stdout=subprocess.PIPE)
    got = np.array([int(s.split()[1]) for s in proc.stdout.splitlines() if s.startswith("eval ")])
    expected = reference(samples, fields)
    assert got.shape == expected.shape
    # Account for the nearest-centipawn rounding and FP32 fused arithmetic.
    np.testing.assert_allclose(got, expected, atol=.505, rtol=0)
    assert "bestmove d8h4" in proc.stdout and "score mate 1" in proc.stdout
    exact = (got == np.round(expected)).sum()
    print(f"{path.name}: {len(got)} scores within rounding tolerance, {exact} exact, mate found")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder) / "test conv.jpc"
        w = np.random.default_rng(234).normal(0, .17, 5041)
        scratch.write_bytes(b"JPCONV01" + w.astype("<f4").tobytes())
        check(scratch)
    for path in list(map(Path, sys.argv[1:])) or sorted(DEFAULT.glob("*.jpc")):
        check(path)
