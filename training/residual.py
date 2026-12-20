"""Fit signed concept contributions and a residual on a frozen JEPA embedding."""

import argparse
import json
import shutil
from pathlib import Path

import torch
import torch.nn.functional as F
from refine import load
from structure import replace_readouts
from train import DEVICE, dataset, save_bin

BATCH = 8192
STEPS = 5
SOURCE = "refined"


def differences(heads):
    return heads[:, 1::2] - heads[:, 2::2]


@torch.no_grad()
def coordinates(model, train):
    """Project each latent coordinate on the four readout differences and intercept."""
    x, y, ids = train
    matrix = torch.zeros(5, 5, dtype=torch.float64, device=DEVICE)
    rhs = matrix.new_zeros((5, 512))
    chunks = []
    for i in ids.split(BATCH):
        z = model.encoder(x[i])
        c = differences(model.head(z))
        a = torch.cat((c, torch.ones_like(c[:, :1])), dim=1)
        # Accumulate small matrices in double precision.
        a = a.double()
        matrix += a.T @ a
        rhs += a.T @ z.double()
        chunks.append(a.float())
    proj = torch.linalg.solve(matrix, rhs).float()
    a = torch.cat(chunks)
    v = y[ids, 0]
    # Iteratively reweighted least squares, Huber delta = 1.5 pawns.
    coef = torch.zeros(5, device=DEVICE)
    for _ in range(12):
        r = (v - a @ coef).abs()
        weight = (1.5 / r.clamp_min(1.5)).unsqueeze(1)
        wt = (a * weight).T
        coef = torch.linalg.solve(wt @ a, wt @ v)
    return coef, proj


def fit(model, train):
    x, y, ids = train
    coef, proj = coordinates(model, train)
    print("Concept weights and intercept", coef.tolist(), flush=True)
    # Learn only on innovations z - E_linear[z | differences]. Hence no global
    # linear contribution of a named difference is counted twice on training data.
    w = torch.nn.Parameter(model.head.weight[0].detach().clone())
    bias = torch.nn.Parameter(coef[4].clone())
    opt = torch.optim.AdamW([w, bias], lr=0.002, weight_decay=0.01)
    for epoch in range(STEPS):
        opt.param_groups[0]["lr"] = 0.002 * (0.5**epoch)
        for i in ids[torch.randperm(len(ids), device=DEVICE)].split(BATCH):
            z = model.encoder(x[i])
            c = differences(model.head(z))
            innovation = z - c @ proj[:4] - proj[4]
            correction = innovation @ w + bias
            prediction = c @ coef[:4] + correction
            target = y[i, 0]
            loss = F.smooth_l1_loss(prediction, target, beta=1.5)
            loss += 6 * F.mse_loss(
                torch.sigmoid(prediction / 2), torch.sigmoid(target / 2)
            )
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        print("Residual epoch", epoch + 1, flush=True)
    # Fold the projection back into a single linear neuron for incremental inference.
    with torch.no_grad():
        offsets = proj @ w
        weights = model.head.weight[1::2] - model.head.weight[2::2]
        intercepts = model.head.bias[1::2] - model.head.bias[2::2]
        model.head.weight[0].copy_(w - offsets[:4] @ weights)
        model.head.bias[0].copy_(bias - offsets[4] - offsets[:4] @ intercepts)
    return coef[:4]


@torch.no_grad()
def validate(model, weight, valid):
    x, y, ids = valid
    values = []
    for i in ids.split(BATCH):
        out = model.head(model.encoder(x[i]))
        parts = differences(out) * weight
        values.append(torch.cat([parts, out[:, :1], y[i, :1]], 1))
    values = torch.cat(values).double()
    concepts = values[:, :4].sum(1)
    residual = values[:, 4]
    target = values[:, 5]
    stats = {}
    for name, est in (("concepts", concepts), ("residual", concepts + residual)):
        stats[name] = {
            "mae_pawns": (target - est).abs().mean().item(),
            "sigmoid_mse": F.mse_loss(
                torch.sigmoid(est / 2), torch.sigmoid(target / 2)
            ).item(),
        }
    stats["mean_absolute_residual_pawns"] = residual.abs().mean().item()
    stats["residual_correlations"] = torch.corrcoef(values[:, :5].T)[4, :4].tolist()
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--structural",
        action="store_true",
        help="Merge space and mobility and fit a pawn structure readout",
    )
    args = parser.parse_args()
    torch.manual_seed(42)
    torch.set_float32_matmul_precision("highest")
    m = load(SOURCE).requires_grad_(False)
    train = dataset(4, 100)
    valid = dataset(0, 4)
    names = ("residual", "concepts")
    components = ["Material", "Space", "Activity", "King safety"]
    extra = {}
    if args.structural:
        names = ("structural", "structural-only")
        components = ["Material", "Activity", "King safety", "Structural"]
        extra = replace_readouts(m, train, valid, BATCH)
        print(extra, flush=True)
    weights = fit(m, train)
    stats = validate(m, weights, valid)
    stats.update(extra)
    print(stats, flush=True)
    for name in names:
        path = Path("models", name + ".nnue")
        if name == names[1]:
            m.head.weight[0].zero_()
            m.head.bias[0].zero_()
        save_bin(Path(str(path) + ".add"), [weights])
        shutil.copyfile(f"models/{SOURCE}.nnue.pred", str(path) + ".pred")
        save_bin(path, [*m.encoder.parameters(), *m.head.parameters()])
        meta = {
            "source": SOURCE,
            "components": components,
            "weights_pawns_per_normalized_unit": weights.tolist(),
            "residual_enabled": name == names[0],
            "parameters": 201485,
            "epochs": STEPS,
            "training_positions": len(train[2]),
            "validation_positions": len(valid[2]),
            "validation": stats,
        }
        path.with_suffix(".json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf8"
        )


if __name__ == "__main__":
    main()
