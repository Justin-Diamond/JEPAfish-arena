"""Four deterministic concepts in mover/opponent order. Run from the repository root."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch


@lru_cache(maxsize=4)
def _paths(device):
    """Required empty squares between an encoded attacker and an occupied target.

    Zero means an unconditional geometric attack. Invalid directions use -1, so
    they always intersect occupancy on a nonempty board. No endpoint is masked.
    """
    masks = np.full((769, 64), -1, dtype=np.int64)
    for feature in range(768):
        piece = (feature // 64) % 6
        rank, file = divmod(feature % 64, 8)
        for dest in range(64):
            r, f = divmod(dest, 8)
            dr, df = r - rank, f - file
            n = max(abs(dr), abs(df))
            if not n:
                continue
            diag = abs(dr) == abs(df)
            straight = not (dr and df)
            if piece == 0:
                allowed = dr == (1 if feature < 384 else -1) and abs(df) == 1
            elif piece == 1:
                allowed = abs(df * dr) == 2
            elif piece == 5:
                allowed = n == 1
            else:
                allowed = (piece in (2, 4) and diag) or (piece in (3, 4) and straight)
            if not allowed:
                continue
            mask = 0
            if piece in (2, 3, 4):
                step = 8 * (dr // n) + df // n
                for i in range(1, n):
                    mask |= 1 << (feature % 64 + i * step)
            masks[feature, dest] = mask
    return torch.from_numpy(masks).to(device)


def _block(x):
    # Each view's own pawns move upwards and are encoded as 0…63.
    p = torch.zeros((len(x), 2, 65), dtype=torch.float32, device=x.device)
    p.scatter_(2, x.long().clamp_max(64), 1)
    pawns = p[:, :, :64].view(-1, 2, 8, 8)
    files = pawns.sum(2)
    doubled = (files - 1).clamp_min(0).sum(2)
    adjacent = torch.zeros_like(pawns)
    adjacent[..., 1:] += pawns[..., :-1]
    adjacent[..., :-1] += pawns[..., 1:]
    isolated = (files * (adjacent.sum(2) == 0)).sum(2)
    enemy = (pawns + adjacent).flip((1, 2))
    ahead = enemy.sum(2, keepdim=True) - enemy.cumsum(2)
    passed = (pawns * (ahead == 0)).sum((2, 3))

    # Compare each source/target pair in the mover's view. A defended friendly
    # target is an attack too. Kings defend pieces but are never counted as exposed.
    ids = x[:, 0].long()
    sq = ids % 64
    occupied = ((1 << sq) * (ids < 768)).sum(1)
    between = _paths(x.device)[ids[:, :, None], sq[:, None, :]]
    attacks = (between & occupied[:, None, None]) == 0
    own = ids < 384
    ours = (attacks & own[:, :, None]).any(1)
    theirs = (attacks & ~own[:, :, None]).any(1)
    exposed = torch.stack([
        ((ids < 320) & theirs & ~ours).sum(1),
        ((ids >= 384) & (ids < 704) & ours & ~theirs).sum(1),
    ], dim=1)
    return torch.cat([doubled / 8, isolated / 8, passed / 8, exposed.float() / 16], 1)


@torch.no_grad()
def targets(x):
    """Return float32 [doubled, isolated, passed, exposed] pairs for train.dataset boards."""
    if x.ndim != 3 or tuple(x.shape[1:]) != (2, 32):
        raise ValueError("Expected train.dataset features of shape (B, 2, 32)")
    result = torch.empty((len(x), 8), device=x.device, dtype=torch.float32)
    for start in range(0, len(x), 4096):
        result[start:start + 4096] = _block(x[start:start + 4096])
    return result


def _check():
    import chess
    import random
    from prepare import encode
    from train import DEVICE, relative_features

    rng = random.Random(391)
    examples, turns, reference = [], [], []
    for _ in range(5):
        b = chess.Board()
        for _ in range(88):
            examples.append(encode(b)[0])
            turns.append(int(not b.turn))
            counts = []
            for color in (b.turn, not b.turn):
                pawns = list(b.pieces(chess.PAWN, color))
                enemy = list(b.pieces(chess.PAWN, not color))
                doubled = len(pawns) - len({s % 8 for s in pawns})
                isolated = sum(not any(abs(s % 8 - t % 8) == 1 for t in pawns) for s in pawns)
                passed = sum(not any(abs(s % 8 - t % 8) <= 1 and
                                     (t // 8 - s // 8) * (1 if color else -1) > 0
                                     for t in enemy) for s in pawns)
                exposed = sum(b.piece_type_at(s) != chess.KING and b.is_attacked_by(not color, s)
                              and not b.is_attacked_by(color, s) for s in chess.scan_forward(b.occupied_co[color]))
                counts.append((doubled/8, isolated/8, passed/8, exposed/16))
            reference.append(np.asarray(counts).T.ravel())
            if b.is_game_over():
                break
            b.push(rng.choice(list(b.legal_moves)))
    labels = torch.zeros((len(examples), 10))
    labels[:, 9] = torch.tensor(turns)
    x, _, _ = relative_features(torch.tensor(examples, dtype=torch.int16), labels, torch.arange(len(examples)))
    for device in sorted({"cpu", DEVICE}):
        np.testing.assert_array_equal(targets(x.to(device)).cpu().numpy(), reference)
        print(device, "verified", len(x), "positions including", sum(turns), "Black to move", flush=True)


def main():
    from train import DEVICE, dataset

    _check()
    dest = Path(__file__).resolve().parents[1] / "runs/wide"
    dest.mkdir(exist_ok=True, parents=True)
    for name, start, stop in (("valid", 0, 4), ("train", 4, 100)):
        parts = []
        for s in range(start, stop, 2):
            x, _, _ = dataset(s, min(stop, s + 2))
            parts.append(targets(x).cpu().numpy())
            del x
        a = np.concatenate(parts)
        path = dest / f"extra-{name}.npy"
        np.save(path, a)
        print(path.name, a.shape, a.dtype, a.mean(0), flush=True)
    if DEVICE == "cuda":
        print("Peak CUDA reserved MiB", torch.cuda.max_memory_reserved() / 2**20)


if __name__ == "__main__":
    main()
