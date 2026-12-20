"""Local single-thread UCI frontend for fanXvirat's pinned LeWM-Chess Space.

Run with the project interpreter, -I -B. See README.txt in the match bundle.
"""
import hashlib
import io
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
SOURCE_SHA = "ad2cd0b3afd43d10ec243585b667bcdf8c9b2c33769e266ee04002e33dc3c55d"
WEIGHTS_SHA = "664a853f3145c72f0cb00d0c56de88ddf03b33c42b851ae8cec66e964495b4a4"
VERSION = "9c73b242795650ba2e90ea97228abcd340657362"
for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[key] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"


def verified(path, digest):
    raw = (ROOT / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected file digest for {path}")
    return raw


verified("train.py", SOURCE_SHA)
sys.path[:0] = [str(ROOT / "runtime"), str(ROOT)]
import chess
import torch
import train as upstream

torch.set_num_threads(1)
torch.set_num_interop_threads(1)


def load():
    raw = verified("lewm_chess_latest.pt", WEIGHTS_SHA)
    ckpt = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
    cfg = upstream.Config()
    for key, value in ckpt["cfg"].items():
        if hasattr(cfg, key):
            setattr(cfg, key, value)
    model = upstream.ChessLeWM(cfg).eval()
    model.load_state_dict(ckpt["model"], strict=True)
    return model


def choose(model, board):
    # Match get_model_move(fen) in the Space. The controller handles game history.
    board = chess.Board(board.fen())
    if board.is_game_over():
        return "0000"
    candidates = upstream.masked_policy_topk(model, board, k=1)
    return (candidates[0] if candidates else next(iter(board.legal_moves))).uci()


def position(words):
    end = words.index("moves") if "moves" in words else len(words)
    board = chess.Board() if words[1] == "startpos" else chess.Board(" ".join(words[2:end]))
    for move in words[end+1:]:
        board.push_uci(move)
    return board


def main():
    model = load()
    board = chess.Board()
    for line in sys.stdin:
        words = line.split()
        if not words:
            continue
        cmd = words[0]
        if cmd == "uci":
            print("id name LeWM-Chess v2")
            print("id author fanXvirat (local UCI adapter)")
            print("uciok", flush=True)
        elif cmd == "isready":
            print("readyok", flush=True)
        elif cmd == "ucinewgame":
            board.reset()
            upstream.fen_to_tensor.cache_clear()
        elif cmd == "position":
            board = position(words)
        elif cmd == "go":
            start = time.perf_counter()
            move = choose(model, board)
            elapsed = round((time.perf_counter() - start) * 1000)
            if move != "0000":
                # One neural call on the root only. No search depth, score or PV continuation.
                print(f"info nodes 1 time {elapsed} pv {move}")
            print(f"bestmove {move}", flush=True)
        elif cmd == "quit":
            break


if __name__ == "__main__":
    main()
