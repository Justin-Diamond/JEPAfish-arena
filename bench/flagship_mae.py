"""Audit exported JEPAfish value heads and the played static blend, on CPU.

Run after training/flagship_curve.py publishes a point. Normal runs reuse
verified results. --check recomputes every point without writing anything.
The trainer, its checkpoints and the online search predictor are never run.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CURVE = ROOT / "public/study-data/flagship-curve.json"
OUT = CURVE.with_name("flagship-mae.json")
REFERENCE = ROOT / "models/dozen-million"
WIDTH = 192
N_VALID = 106_199


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validation(hashes):
    """Reconstruct exactly the four-plies-available subset from each shard."""
    rows = []
    for n, expected in enumerate(hashes):
        source = ROOT / f"data/shard{n:03}.npz"
        require(digest(source) == expected, f"Wrong validation shard {n}")
        with np.load(source, allow_pickle=False) as data:
            x, y, ids = data["x"], data["y"], data["valid"]
        require(x.shape == (len(y), 32) and y.shape[1] == 10
                and len(x) - len(ids) == 500 * 4 and ids[0] >= 0
                and ids[-1] + 4 < len(x) and (np.diff(ids) > 0).all(),
                f"Invalid validation starts in {source}")
        rows.append((x[ids], y[ids, 9], y[ids, 0]))
    x, black, labels = (np.concatenate(a) for a in zip(*rows))
    require(len(x) == N_VALID and np.isin(black, (0, 1)).all()
            and 0 <= x.min() and x.max() <= 768, "Invalid boards or side to move")
    # The shard stores White's evaluation. The model and the engine's UCI
    # 'eval' command score from the mover's perspective. Clip targets only.
    side = np.where(black == 1, -1, 1).astype(np.int32)
    targets = side * np.clip(labels.astype(np.float64), -14, 14)
    # The engine adds features in order of absolute square, irrespective
    # of color. Keep this order even when the mover is Black.
    squares = np.where(x == 768, 64, x % 64)
    x = np.take_along_axis(x, squares.argsort(axis=1), axis=1)
    return x, side, targets


def rule_scores(x, side):
    """Exact material and placement, including the 13/14-piece boundary."""
    table = np.zeros((2, 769), dtype=np.int32)
    for feature in range(768):
        piece, square = divmod(feature, 64)
        rank, file = divmod(square, 8)
        sign = 1 if piece < 6 else -1
        if sign < 0:
            rank = 7 - rank
        c = 14 - abs(2 * file - 7) - abs(2 * rank - 7)
        for endgame in (0, 1):
            values = (100 + 2 * rank**2 + c, 320 + 5*c, 330 + 2*c,
                      500 + 20 * (rank == 6), 900, (4 if endgame else -3) * c)
            table[endgame, feature] = sign * values[piece % 6]
    phase = (np.count_nonzero(x != 768, axis=1) < 14).astype(np.int8)
    return side * table[phase[:, None], x].sum(axis=1, dtype=np.int32)


def value_scores(x, side, weights):
    """CPU equivalent of Acc::reset, Acc::score in engine/nnue.hpp."""
    net = np.frombuffer(weights, dtype="<f4")
    require(net.size == 787*WIDTH + 9 and np.isfinite(net).all(), "Invalid evaluator")
    features = net[:769*WIDTH].reshape(769, WIDTH).copy()
    bias = features[768].copy()
    features[768] = 0  # Input padding
    head = net[769*WIDTH:771*WIDTH].reshape(-1, 8).astype(np.float64)
    output = np.empty(len(x), dtype=np.float32)
    for lo in range(0, len(x), 2048):
        sl = slice(lo, lo + 2048)
        raw = x[sl]
        flipped = np.where(raw == 768, 768, ((raw + 384) % 768) ^ 56)
        encoded = np.empty((len(raw), 2, WIDTH), dtype=np.float32)
        for view in (0, 1):
            ids = np.where(((side[sl] < 0) ^ bool(view))[:, None], flipped, raw)
            acc = encoded[:, view]
            acc[:] = bias
            for idx in ids.T:
                acc += features[idx]
        np.clip(encoded, 0, 1, out=encoded)
        # Match the eight AVX lanes. A wider intermediate emulates a fused
        # multiply-add with one float32 rounding after each accumulation.
        lanes = np.zeros((len(raw), 8), dtype=np.float32)
        for layer, row in zip(encoded.reshape(len(raw), -1, 8).transpose(1, 0, 2), head):
            lanes[:] = lanes + layer * row
        for stride in (4, 2, 1):
            lanes[:, :stride] += lanes[:, stride:2*stride]
        output[sl] = lanes[:, 0] + net[-9]
    return output


def static_scores(raw, rules):
    # C++ round is away from zero on halves. Signed integer division by
    # two truncates toward zero, including for odd negative scores.
    cp = np.clip(raw * np.float32(100), -20000, 20000).astype(np.float64)
    neural = np.copysign(np.floor(np.abs(cp) + 0.5), cp).astype(np.int32)
    static = np.trunc((neural + rules) / 2).astype(np.int32)
    return neural, static


def native_queries(x, side):
    """Replay every sample through UCI eval, without invoking search.

    Castling, en passant and clock fields are absent in these features and
    unused by both halves of the static score. Set those fields to neutral.
    """
    # FEN writes rank 8 first, whereas the low six feature bits start at a1.
    board = np.frombuffer(b"/".join([b"."*8]*8), dtype=np.uint8)
    ranks = np.tile(board, (len(x), 1))
    rows, columns = np.nonzero(x < 768)
    ids = x[rows, columns]
    squares = (ids % 64) ^ 56
    ranks[rows, squares + squares//8] = np.frombuffer(b"PNBRQKpnbrqk", dtype=np.uint8)[ids//64]
    blanks = re.compile(rb"\.+")
    commands = bytearray()
    for row, turn in zip(ranks, side):
        pieces = blanks.sub(lambda m: str(len(m[0])).encode(), row.tobytes())
        commands.extend(b"position fen " + pieces + (b" w" if turn == 1 else b" b") + b" - - 0 1\neval\n")
    return bytes(commands) + b"quit\n"


def check_native(folder, queries, static):
    model = (folder / "dozen.nnue").relative_to(ROOT).as_posix()
    commands = f"setoption name Model value {model}\nsetoption name Mode value super\n".encode()
    run = subprocess.run([ROOT / "engine/super384.exe"], cwd=ROOT, input=commands + queries,
                         stdout=subprocess.PIPE, timeout=90, check=True)
    lines = run.stdout.splitlines()
    require(len(lines) == N_VALID and all(line.startswith(b"eval ") for line in lines),
            f"Invalid native response for {model}")
    native = np.fromiter((int(line[5:]) for line in lines), dtype=np.int32)
    require(np.array_equal(native, static), f"Native score mismatch for {model}")


def checkpoint(point, config):
    games = point["games"]
    folder = REFERENCE if games == 1_000_000 else ROOT / f"runs/flagship-curve/{games//1000:03}k"
    settings = json.loads((folder / "config.json").read_bytes())
    meta = json.loads((folder / "dozen.json").read_bytes())
    require(settings == dict(config, train_hashes=config["train_hashes"][:games//50_000])
            and meta["training_games"] == games and meta["training_positions"] == point["positions"]
            and meta["validation_positions"] == N_VALID and meta["selected_epoch"] == point["epoch"]
            and meta["metrics"]["mae_pawns"] == point["maePawns"]
            and meta["trainable_evaluator_parameters"] == 148033
            and meta["training_only_predictor_parameters"] == 49600, f"Metadata mismatch for {games}")
    weights = (folder / "dozen.nnue").read_bytes()
    require(hashlib.sha256(weights).hexdigest() == point["sha256"] == meta["sha256"]
            and digest(folder / "dozen.predictor") == point["predictorSha256"] == meta["predictor_sha256"],
            f"Model hash mismatch for {games}")
    if folder == REFERENCE:
        require(digest(ROOT / "public/engine/JEPAfish-384.nnue") == point["sha256"]
                and digest(ROOT / "public/engine/JEPAfish-live.pred") == point["predictorSha256"],
                "Endpoint differs from released evaluator or predictor")
    return folder, weights


def measure(curve, previous, native=False):
    config = json.loads((REFERENCE / "config.json").read_bytes())
    games = [p["games"] for p in curve["points"]]
    steps = range(50_000, 1_000_001, 50_000)
    require(curve["validationHashes"] == config["validation_hashes"]
            and len(curve["validationHashes"]) == 4 and curve["blocks"] == config["train_hashes"]
            and curve["validationPositions"] == N_VALID and curve["validationGames"] == 2000
            and games == sorted(set(games)) and games[-1] == 1_000_000
            and set(games) <= set(steps) and curve["complete"] == (len(games) == len(steps)),
            "Invalid training series")
    x, side, targets = validation(curve["validationHashes"])
    rules = rule_scores(x, side)
    queries = native_queries(x, side) if native else None

    def mae(values):
        return round(float(np.abs(values - targets).mean()), 9)

    script = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    header = dict(model="JEPAfish", validationGames=2000, validationPositions=len(x),
                  validationHashes=curve["validationHashes"], scriptSha256=hashlib.sha256(script).hexdigest(),
                  classicalMaePawns=mae(rules / 100),
                  method="MAE in pawns against annotations clipped to ±14 for the side to move. "
                         "maePawns is the trainer result. neuralMaePawns independently reads the "
                         "exported float32 weights. roundedNeuralMaePawns uses engine centipawns. "
                         "staticMaePawns uses the equally weighted neural and rule scores with "
                         "integer truncation. No search or live prediction is performed.")
    cache = {}
    if all(previous.get(k) == v for k, v in header.items()):
        cache = {p["games"]: p for p in previous["points"]}
    result = []
    for point in curve["points"]:
        folder, weights = checkpoint(point, config)
        row = {k: point[k] for k in ("games", "positions", "epoch", "sha256", "predictorSha256", "maePawns")}
        old = cache.get(row["games"], {})
        if not native and all(old.get(k) == v for k, v in row.items()):
            row = old
        else:
            raw = value_scores(x, side, weights)
            neural, static = static_scores(raw, rules)
            if native:
                check_native(folder, queries, static)
            row.update(neuralMaePawns=mae(raw), roundedNeuralMaePawns=mae(neural / 100),
                       staticMaePawns=mae(static / 100))
        require(abs(row["maePawns"] - row["neuralMaePawns"]) < 0.0001,
                f"Neural MAE differs from training for {row['games']} games")
        result.append(row)
        print(f"{row['games']:>7} games  neural {row['neuralMaePawns']:.7f}  "
              f"static {row['staticMaePawns']:.7f}  rules {header['classicalMaePawns']:.7f}"
              + (" (cached)" if row is old else " (native verified)" if native else ""), flush=True)
    return dict(header, complete=curve["complete"], points=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Recompute and compare without writing")
    parser.add_argument("--native", action="store_true", help="Also compare every static score to super384.exe")
    args = parser.parse_args()
    source = CURVE.read_bytes()
    previous = json.loads(OUT.read_bytes()) if OUT.exists() else {}
    result = measure(json.loads(source), {} if args.check else previous, args.native)
    require(source == CURVE.read_bytes(), "New checkpoint published during audit. Run again.")
    if args.check:
        require(result == previous, "Saved validation series differs from the current audit")
    elif previous != result:
        temp = OUT.with_suffix(".part")
        temp.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
        temp.replace(OUT)


if __name__ == "__main__":
    main()
