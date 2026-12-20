"""Matched NNUE and temporal JEPA. Run from project root after prepare.py."""

import argparse
import copy
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from structure import targets
from torch import nn

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
torch.set_num_threads(4)
torch.set_float32_matmul_precision("high")


def dataset(start, stop):
    if stop - start > 100:
        # Transform a few shards at a time. Avoid retaining full-size mirrored
        # copies, int64 indices and CUDA advanced indexing scratch together.
        sizes = []
        for s in range(start, stop):
            with np.load(f"data/shard{s:03}.npz") as d:
                sizes.append((len(d["x"]), len(d["valid"])))
        rows, positions = np.sum(sizes, axis=0).tolist()
        boards = torch.empty((rows, 2, 32), dtype=torch.int16, device=DEVICE)
        labels = torch.empty((rows, 9), dtype=torch.float32, device=DEVICE)
        ids = torch.empty(positions, dtype=torch.int64, device=DEVICE)
        n = k = 0
        for s in range(start, stop, 16):
            b, y, ind = dataset(s, min(s + 16, stop))
            boards[n : n + len(b)] = b
            labels[n : n + len(y)] = y
            ids[k : k + len(ind)] = n + ind
            n += len(b)
            k += len(ind)
        assert (n, k) == (rows, positions)
        return boards, labels, ids
    xs, ys, indices = [], [], []
    n = 0
    for shard in range(start, stop):
        with np.load(f"data/shard{shard:03}.npz") as d:
            xs.append(d["x"])
            ys.append(d["y"])
            indices.append(d["valid"] + n)
            n += len(xs[-1])
    x, y, valid = (
        torch.from_numpy(np.concatenate(a)).to(DEVICE) for a in (xs, ys, indices)
    )
    return relative_features(x, y, valid)


def relative_features(x, y, valid):
    # Store relative features as shorts. 768 is a padding bucket.
    black = y[:, 9].bool()
    y[:, 0] = torch.where(black, -y[:, 0], y[:, 0]).clamp(-14, 14)
    pairs = y[:, 1:9].reshape(-1, 4, 2)
    pairs[black] = pairs[black].flip(-1)
    opposite = torch.where(x == 768, 768, ((x + 384) % 768) ^ 56)
    both = torch.stack([x, opposite], dim=1)
    both[black] = both[black].flip(1)
    return both, y[:, :9].contiguous(), valid.long()


class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.feature = nn.Parameter(torch.randn(768, 256) * 0.028)
        self.bias = nn.Parameter(torch.full((256,), 0.09))

    def forward(self, x):
        # Dense GEMM during training, exactly equivalent to sparse summation at inference.
        a = self.bias.new_zeros((len(x) * 2, 769))
        a.scatter_(1, x.reshape(-1, 32).long(), 1.0)
        return (a[:, :768] @ self.feature + self.bias).clamp(0, 1).reshape(-1, 512)


class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = Encoder()
        self.head = nn.Linear(512, 9)
        self.predictor = nn.Sequential(
            nn.Linear(512, 64), nn.ReLU(), nn.Linear(64, 512)
        )
        with torch.no_grad():
            self.predictor[-1].weight.mul_(0.1)
            self.predictor[-1].bias.zero_()

    def forecast(self, z):
        return (z + self.predictor(z)).clamp(0, 1)


def save_bin(path, parameters):
    with path.with_suffix(path.suffix + ".tmp").open("wb") as f:
        for param in parameters:
            weights = param.detach().cpu().numpy().astype("<f4")
            if not np.isfinite(weights).all():
                raise ValueError("Nonfinite weights")
            f.write(weights.tobytes())
    Path(f.name).replace(path)


def structural_data(data):
    """Leave the original labels available for controls and other training runs."""
    x, original, idx = data
    y = original.clone()
    y[:, 3:5] = (original[:, 3:5] + original[:, 5:7]) * 0.5
    y[:, 5:7] = original[:, 7:9]
    y[:, 7:9] = torch.cat([targets(part) for part in x.split(8192)])
    return x, y, idx


def evaluate(m, data, predict, structural=False):
    X, Y, idx = data
    records = []
    with torch.no_grad():
        for batch in idx.split(4096):
            z = m.encoder(X[batch])
            out = m.head(z)
            error = (out - Y[batch]).abs()
            metrics = [
                error[:, 0],
                (
                    torch.sigmoid(out[:, 0] / 2) - torch.sigmoid(Y[batch, 0] / 2)
                ).square(),
            ]
            metrics.extend(
                (err.mean(1) * scale)
                for err, scale in zip(error[:, 1:].split(2, 1), (40, 100, 100, 100))
            )
            if predict:
                future = m.encoder(X[batch + 4])
                pred = m.forecast(z)
                metrics.extend(
                    [(z - future).square().mean(1), (pred - future).square().mean(1)]
                )
                for v in (out, m.head(pred)):
                    metrics.append((v[:, 1:] - Y[batch + 4, 1:]).abs().mean(1))
            records.append(torch.stack(metrics, dim=1))
    names = [
        "mae_pawns",
        "sigmoid_mse",
        "material_mae",
        "space_mae",
        "activity_mae",
        "safety_mae",
        "copy_latent_mse",
        "predicted_latent_mse",
        "copy_concept_mae",
        "predicted_concept_mae",
    ]
    if structural:
        names[3:6] = ["activity_mae", "safety_mae", "structural_mae"]
    return dict(zip(names, torch.cat(records).mean(0).tolist()))


def batches(data, epoch, size):
    if hasattr(data, "batches"):
        yield from data.batches(epoch, size)
        return
    x, y, idx = data
    for ids in idx[torch.randperm(len(idx), device=DEVICE)].split(size):
        yield x, y, ids


def fit(m, data, valid, mode, args, epochs):
    predictive = mode in ["jepa", "structural-jepa", "unsup", "joint", "multi"]
    if mode == "structural-jepa":
        data = structural_data(data)
        valid = structural_data(valid)
    if mode == "multi":
        X, Y, idx = data
        # The four-step index omits the final four rows of each game.
        # Count consecutive valid starts ahead to prevent crossing any game boundary.
        ok = torch.zeros(len(X) + 16, device=DEVICE, dtype=torch.bool)
        ok[idx] = True
        can_extend = {}
        for h in (8, 16):
            mask = ok.clone()
            for n in range(1, h - 3):
                mask[:-n].logical_and_(ok[n:])
            can_extend[h] = mask
        m.aux = nn.ModuleDict({str(h): copy.deepcopy(m.predictor) for h in (2, 8, 16)})
    target = copy.deepcopy(m.encoder).requires_grad_(False)
    streamed = hasattr(data, "batches")
    count = data.count if streamed else len(data[2])
    steps = data.steps(args.batch) if streamed else math.ceil(count / args.batch)
    if mode == "probe":
        m.encoder.requires_grad_(False)
    opt = torch.optim.AdamW(
        m.parameters(), lr=0.003, weight_decay=0.01, fused=DEVICE == "cuda"
    )
    weights = valid[1].new_ones(8)
    step = 0
    best_error = float("inf")
    best_model = None
    best_stats = None
    first_epoch = 0
    checkpoint = getattr(args, "epoch_checkpoint", None)
    if checkpoint is not None:
        restored = checkpoint.restore(m, target, opt)
        if restored is not None:
            first_epoch, step, best_model, best_stats = restored
            best_error = best_stats["sigmoid_mse"]
    t = time.time()
    for epoch in range(first_epoch, epochs):
        total = 0
        for X, Y, ids in batches(data, epoch, args.batch):
            if len(ids) < 2:
                continue
            progress = step / (epochs * steps)
            opt.param_groups[0]["lr"] = 0.00025 + 0.00275 * 0.5 * (
                1 + math.cos(math.pi * progress)
            )
            opt.zero_grad(set_to_none=True)
            z = m.encoder(X[ids])
            loss = 0
            if mode != "unsup":
                y = Y[ids]
                out = m.head(z)
                # Bounded objective plus Huber tail for the supervised evaluation.
                value = F.smooth_l1_loss(out[:, 0], y[:, 0], beta=1.5)
                outcome = F.mse_loss(
                    torch.sigmoid(out[:, 0] / 2), torch.sigmoid(y[:, 0] / 2)
                )
                concept = ((out[:, 1:] - y[:, 1:]).square() * weights).mean()
                loss = value + 6 * outcome + 12 * concept
                if getattr(args, "extra_targets", None) is not None:
                    # The CNN reads its final 32 channels. Named selectors use both views.
                    aux = m.extra(z if getattr(args, "extra_full", False) else z[:, -32:])
                    loss = loss + 12 * F.mse_loss(aux, args.extra_targets[ids])
            if mode == "baseline" and args.match_jepa_rng:
                # Consume the same mask draw as JEPA, so later minibatch
                # permutations stay aligned without a temporal gradient.
                torch.rand_like(z)
            if predictive:
                h = (4, 2, 8, 16)[step % 4] if mode == "multi" else 4
                # At the end of a line keep the supervised sample and mask the invalid long target.
                eligible = can_extend[h][ids] if h > 4 else None
                offset = torch.where(eligible, h, 4) if h > 4 else h
                with torch.no_grad():
                    goal = target(X[ids + offset])
                # Partial latent masking and a variance floor discourage copying and collapse.
                masked = z.masked_fill(torch.rand_like(z) < 0.12, 0.0)
                prediction = (
                    m.forecast(masked)
                    if h == 4
                    else (masked + m.aux[str(h)](masked)).clamp(0, 1)
                )
                error = (goal - prediction).square().mean(1)
                temporal = (
                    error.mean()
                    if h <= 4
                    else (error * eligible).sum() / eligible.sum().clamp_min(1)
                )
                variance = F.relu(
                    0.095 - torch.sqrt(z.var(0, unbiased=False) + 1e-5)
                ).mean()
                loss = loss + args.weight * (temporal + variance * 0.5)
                if mode == "joint":
                    loss = loss + 5 * F.mse_loss(
                        m.head(prediction)[:, 1:], Y[ids + 4, 1:]
                    )
            loss.backward()
            torch.nn.utils.clip_grad_norm_(m.parameters(), 5.0)
            opt.step()
            if predictive:
                with torch.no_grad():
                    for a, b in zip(target.parameters(), m.encoder.parameters()):
                        a.lerp_(b, 0.025)
            step += 1
            total += loss.detach() * len(ids)
            if streamed:
                del X, Y, ids
        metrics = (
            {}
            if mode == "unsup"
            else evaluate(
                m, valid, predictive or mode == "probe", mode == "structural-jepa"
            )
        )
        print(
            mode,
            epoch + 1,
            "loss",
            round(total.item() / count, 5),
            "time",
            round(time.time() - t, 2),
            metrics,
            flush=True,
        )
        if (
            args.best
            and mode in ("jepa", "baseline")
            and metrics["sigmoid_mse"] < best_error
        ):
            best_error = metrics["sigmoid_mse"]
            best_model = copy.deepcopy(m.state_dict())
            best_stats = {**metrics, "selected_epoch": epoch + 1}
        if checkpoint is not None:
            checkpoint.save(epoch + 1, step, m, target, opt, metrics, best_model, best_stats)
    if best_model is not None:
        m.load_state_dict(best_model)
        return best_stats
    return metrics


def train(args, trainset=None):
    print("Device", DEVICE, flush=True)
    if trainset is None:
        trainset = dataset(4, args.shards)
    streamed = hasattr(trainset, "batches")
    count = trainset.count if streamed else len(trainset[2])
    valid = dataset(0, 4)
    print("Positions:", count, len(valid[2]), flush=True)
    for name in args.models:
        torch.manual_seed(args.seed)
        m = Model().to(DEVICE)
        stats = fit(m, trainset, valid, name, args, args.epochs)
        if name == "unsup":
            # Post-hoc readouts. The latent-only player never uses these for decisions.
            stats = fit(m, trainset, valid, "probe", args, args.epochs)
        path = Path(f"models/{args.prefix}{name}.nnue")
        save_bin(path, [*m.encoder.parameters(), *m.head.parameters()])
        if name != "baseline":
            save_bin(Path(str(path) + ".pred"), m.predictor.parameters())
        meta = {
            "kind": name,
            "device": DEVICE,
            "seed": args.seed,
            "batch": args.batch,
            "epochs": args.epochs,
            "training_positions": count,
            "validation_positions": len(valid[2]),
            "shards": args.shards,
            "horizon": 4 if name != "baseline" else None,
            "je_p_weight": args.weight if name != "baseline" else 0,
            "metrics": stats,
        }
        if streamed:
            meta["streaming"] = trainset.description
        if name == "multi":
            meta["training_horizons"] = [2, 4, 8, 16]
        if name == "baseline" and args.match_jepa_rng:
            meta["match_jepa_mask_rng"] = True
        if name == "structural-jepa":
            meta["components"] = ["Material", "Activity", "King safety", "Structural"]
        path.with_suffix(".json").write_text(json.dumps(meta, indent=2))
        print("Exported", path, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "models",
        nargs="+",
        choices=["baseline", "jepa", "structural-jepa", "unsup", "joint", "multi"],
    )
    parser.add_argument("--shards", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--batch", type=int, default=4096)
    parser.add_argument("--epochs", type=int, default=7)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--weight", type=float, default=4.0)
    parser.add_argument(
        "--match-jepa-rng",
        action="store_true",
        help="Match JEPA's mask RNG consumption during supervised baseline training",
    )
    parser.add_argument(
        "--best",
        action="store_true",
        help="Select the JEPA epoch with lowest validation sigmoid MSE",
    )
    Path("models").mkdir(exist_ok=True)
    train(parser.parse_args())
