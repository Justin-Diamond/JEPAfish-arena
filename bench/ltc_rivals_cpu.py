"""One-thread CPU UCI hosts for the original Antix5 and LeWM playing policies.

Packaged as chessjepa-cpu.py and lewm.py. Each uses its adjacent .bin
graph so the existing Arena importer fingerprints the host and the network.
"""
import os
import sys
import time
from pathlib import Path

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[key] = "1"

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
if os.name == "nt":
    sys.path.insert(0, str(ROOT / ".rivals/chessjepa-antix5/runtime"))
else:
    sys.path.insert(0, str(ROOT / "pylib"))
import chess
import numpy as np
import onnxruntime as ort


def load(path):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])


def cell(piece, sq):
    """The exported LeWM graph looks up exact upstream image patches for these IDs."""
    color = (chess.square_rank(sq) + chess.square_file(sq)) % 2
    kind = 0 if piece is None else piece.piece_type + (0 if piece.color else 6)
    return color * 13 + kind


def cells(board):
    # Image coordinates run from a8 to h1.
    return np.array([cell(board.piece_at(i ^ 56), i ^ 56) for i in range(64)], dtype=np.int64)


def index(move):
    base = 64 * move.from_square + move.to_square
    if move.promotion is None:
        return base
    return 4096 + 4 * base + (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT).index(move.promotion)


def lewm(model, board):
    # As in fanXvirat's get_model_move, evaluate the FEN alone and mask illegal moves.
    board = chess.Board(board.fen())
    if board.is_game_over():
        return "0000", 0
    logits, = model.run(["logits"], {"cells": cells(board)})
    move = max(board.legal_moves, key=lambda m: logits[0, index(m)])
    return move.uci(), 1


def features(board):
    a = np.zeros((64, 8), dtype=np.float32)
    a[:, 0] = 1
    for square, piece in board.piece_map().items():
        idx = square if board.turn else square ^ 56
        a[idx, 0] = 0
        a[idx, piece.piece_type] = 1
        a[idx, 7] = piece.color == board.turn
    return a


def chessjepa(model, board):
    # Same tie order, tactical and draw handling as the pinned GPU frontend.
    board = board.copy(stack=False)
    if board.is_game_over() or board.is_fifty_moves():
        return "0000", 0
    legal = sorted(board.legal_moves, key=lambda m: m.uci())
    moves, inputs = [], []
    for visited, move in enumerate(legal, 1):
        board.push(move)
        if board.is_checkmate():
            return move.uci(), visited
        if not board.is_game_over() and not board.is_fifty_moves():
            inputs.append(features(board))
            moves.append(move)
        board.pop()
    if not moves:
        return legal[0].uci(), len(legal)
    best, value = None, float("-inf")
    # Antix5's original ONNX model takes exactly two children per call.
    for i in range(0, len(moves), 2):
        batch = np.stack([inputs[i], inputs[min(i + 1, len(inputs) - 1)]])
        scores, = model.run(["scores"], {"boards": batch})
        for move, pair in zip(moves[i:i+2], scores.reshape(2, 2)):
            diff = max(1., float(pair[0])) - max(1., float(pair[1]))
            if diff > value:
                best, value = move, diff
    return best.uci(), len(legal)


def position(words):
    end = words.index("moves") if "moves" in words else len(words)
    board = chess.Board() if words[1] == "startpos" else chess.Board(" ".join(words[2:end]))
    for move in words[end+1:]:
        board.push_uci(move)
    return board


def main():
    choose, name, author, depth = {
        "lewm": (lewm, "LeWM-Chess v2", "fanXvirat", ""),
        "chessjepa": (chessjepa, "ChessJEPA 1750 Difference", "Antix5", "depth 1 "),
    }[HERE.stem.removesuffix("-cpu")]
    model = load(HERE.with_suffix(".bin"))
    board = chess.Board()
    for line in sys.stdin:
        words = line.split()
        if not words:
            continue
        cmd = words[0]
        if cmd == "uci":
            print("id name", name)
            print("id author", author, "(local UCI adapter)")
            print("uciok", flush=True)
        elif cmd == "isready":
            print("readyok", flush=True)
        elif cmd == "ucinewgame":
            board.reset()
        elif cmd == "position":
            board = position(words)
        elif cmd == "go":
            start = time.perf_counter()
            move, nodes = choose(model, board)
            elapsed = round((time.perf_counter() - start) * 1000)
            if move != "0000":
                print(f"info {depth}nodes {nodes} time {elapsed} pv {move}")
            print("bestmove", move, flush=True)
        elif cmd == "quit":
            break


if __name__ == "__main__":
    main()
