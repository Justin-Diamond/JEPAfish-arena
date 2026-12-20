"""One-ply JEPA using only successive piece placements. Run from the repo root.

Both boards are oriented for the player who is about to move. The exported
model has no value head. A player can compare the predicted embedding to the
embeddings of legal successors without assigning a score in centipawns.
"""
from copy import deepcopy
import hashlib
import json
import time

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from conv_pilot import BATCH, DEVICE, OUT, SEED, batches, board, encoder

EPOCHS = 4
EMA_STEP = .02
PARAMS = 9184


def pairs(start, stop):
    # Only read piece-square lists and within-game indices. The shard writer
    # starts at ply six (White to move), skipping the last four starts per game.
    # This lets us recover the original mover without reading the labels array.
    blocks = []
    for shard in range(start, stop):
        with np.load(f"data/shard{shard:03}.npz") as d:
            x, idx = d["x"], d["valid"]
        if len(idx) == 0:
            continue
        starts = np.r_[True, np.diff(idx) != 1]
        first = np.maximum.accumulate(np.where(starts, idx, 0))
        black = (idx - first) % 2 == 1
        cur_next = np.stack([x[idx], x[idx + 1]], axis=1)
        other = cur_next[black]
        cur_next[black] = np.where(other == 768, 768, ((other + 384) % 768) ^ 56)
        blocks.append(cur_next)
    return torch.from_numpy(np.concatenate(blocks)).to(DEVICE)


def predictor():
    p = nn.Sequential(nn.Conv2d(16, 32, 3, padding=1, bias=False),
                      nn.BatchNorm2d(32), nn.ReLU(), nn.Conv2d(32, 16, 1))
    with torch.no_grad():
        p[-1].weight.mul_(.10)
        p[-1].bias.zero_()
    return p.to(DEVICE, memory_format=torch.channels_last)


@torch.no_grad()
def validate(model, pred, data):
    model.eval()
    pred.eval()
    totals = []
    for pair in data.split(BATCH):
        now = model(board(pair))
        later = model(board(pair[:, 1:]))
        delta = pred(now)
        cosine = F.cosine_similarity(delta.flatten(1), (later-now).flatten(1)).mean()
        totals.append(len(pair)*torch.stack([F.mse_loss(now, later),
                      F.mse_loss(now+delta, later), cosine, now.std(), delta.square().mean()]))
    copy, mse, cos, std, power = (torch.stack(totals).sum(0)/len(data)).tolist()
    if not (copy > 1e-8 and power > 1e-10 and std > .01):
        raise RuntimeError("Degenerate predictor or encoder")
    return dict(persistence_mse=copy, prediction_mse=mse, gain_pct=100*(1-mse/copy),
                change_cosine=cos, embedding_std=std, prediction_change_rms=power**.5)


@torch.no_grad()
def save(model, pred):
    arrays = []
    for conv, bn in ((model[0],model[1]), (model[3],model[4]), (pred[0],pred[1])):
        scale = bn.weight / (bn.running_var + bn.eps).sqrt()
        arrays.extend([conv.weight*scale[:,None,None,None], bn.bias-bn.running_mean*scale])
    arrays.extend([pred[3].weight, pred[3].bias])
    weights = np.concatenate([t.cpu().numpy().reshape(-1) for t in arrays]).astype("<f4")
    assert len(weights)==PARAMS and np.isfinite(weights).all()
    buf = b"JPPURE01" + weights.tobytes()
    (OUT/"pure.jpp").write_bytes(buf)
    return hashlib.sha256(buf).hexdigest()


def main():
    began = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(SEED)
    data, valid = pairs(4, 100), pairs(0, 4)
    ids = torch.arange(len(data), device=DEVICE)
    model = encoder()
    # A fixed final BN scale and offset remove the trivial scale-to-zero solution.
    model[4].requires_grad_(False)
    target = deepcopy(model).requires_grad_(False)
    pred = predictor()
    opt = torch.optim.AdamW([*model.parameters(), *pred.parameters()], lr=.002)
    stats = dict(training_games=48000, validation_games=2000, training_positions=len(data),
                 validation_positions=len(valid), seed=SEED, horizon=1, batch=BATCH,
                 params=PARAMS, device=DEVICE, ema_step=EMA_STEP, history=[])
    print(stats, flush=True)
    for epoch in range(EPOCHS):
        model.train()
        pred.train()
        opt.param_groups[0]["lr"] = .002 * .55**epoch
        for i in batches(ids, epoch):
            pair = data[i]
            z = model(board(pair))
            goal = target(board(pair[:, 1:]))
            # Most squares persist. Train the predictor on the residual, with
            # no gradient shortcut through the identity path. The direction
            # term rewards learning which features change on the next board.
            change = goal - z.detach()
            delta = pred(z)
            alignment = F.cosine_similarity(delta.flatten(1), change.flatten(1)).mean()
            loss = F.mse_loss(delta, change) + .01*(1-alignment)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            with torch.no_grad():
                for t, p in zip(target.parameters(), model.parameters()):
                    t.lerp_(p, EMA_STEP)
        metrics = validate(model, pred, valid)
        stats["history"].append(metrics)
        stats.update(metrics, epochs=epoch+1, sha256=save(model, pred),
                     elapsed_s=round(time.monotonic()-began,2))
        (OUT/"pure.json").write_text(json.dumps(stats, indent=2, allow_nan=False)+"\n", encoding="utf8")
        print("JEPA epoch", epoch+1, metrics, "elapsed", stats["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()
