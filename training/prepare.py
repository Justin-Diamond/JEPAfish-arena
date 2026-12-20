"""Stream PGNs into game-disjoint shards with white-oriented features and labels."""

import multiprocessing as mp
import re
import time
from pathlib import Path

import chess
import numpy as np

ANNOTATION = re.compile(r"(\S+?)[?!]*\s*\{\s*\[%eval ([^]]+)\]")
VALUES = (0, 1, 3, 3, 5, 9, 0)


def encode(b):
    features = []
    att = [0, 0]
    labels = [0.0] * 8
    for j in (0, 1):
        color = not j
        occ = b.occupied_co[color]
        mobility = 0
        material = 0
        for sq in chess.scan_forward(occ):
            pt = b.piece_type_at(sq)
            features.append((pt - 1 + 6 * j) * 64 + sq)
            a = b.attacks_mask(sq)
            att[j] |= a
            if pt not in (1, 6):
                mobility += (a & ~occ).bit_count()
            material += VALUES[pt]
        labels[j] = material / 40
        labels[4 + j] = min(1, mobility / 48)
    for j in (0, 1):
        half = 0xFFFFFFFF if j else 0xFFFFFFFF00000000
        labels[2 + j] = (att[j] & half).bit_count() / 32
        king = b.king(not j)
        ring = chess.BB_KING_ATTACKS[king]
        danger = (att[1 - j] & (ring | 1 << king)).bit_count()
        shield = (b.occupied_co[not j] & b.pawns & ring).bit_count()
        labels[6 + j] = min(1, max(0, 0.65 + 0.11 * shield - 0.16 * danger))
    return features + [768] * (32 - len(features)), labels


def generate(item):
    group, lines = item
    target = Path(f"data/shard{group:03}.npz")
    if target.exists():
        return group, 0
    x = []
    y = []
    valid = []
    for line in lines:
        b = chess.Board()
        start = len(x)
        for san, raw in ANNOTATION.findall(line):
            try:
                b.push_san(san)
                v = (18 if "-" not in raw else -18) if "#" in raw else float(raw)
            except ValueError:
                break
            if b.ply() < 6:
                continue
            features, labels = encode(b)
            x.append(features)
            y.append([v, *labels, int(not b.turn)])
        valid.extend(range(start, len(x) - 4))
    tmp = target.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        np.savez(
            f,
            x=np.asarray(x, dtype=np.int16),
            y=np.asarray(y, dtype=np.float32),
            valid=np.asarray(valid, dtype=np.int32),
        )
    tmp.replace(target)
    return group, len(valid)


if __name__ == "__main__":
    t = time.time()
    lines = Path("data/lines.txt").read_text(encoding="utf8").splitlines()
    with mp.Pool(6) as pool:
        for g, n in pool.imap_unordered(
            generate, enumerate(lines[i : i + 500] for i in range(0, len(lines), 500))
        ):
            print(g, n, round(time.time() - t, 1), flush=True)
