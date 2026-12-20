"""Frozen 712 diagnostics. Run after scale_ablation.py from the repository root."""
import json

import torch

from scale_ablation import BATCH, DEVICE, FIT, KEYS, RIDGE, TARGET, concept_scores, dataset, fit_sample, restore


def choose(g, h):
    """Forward selection by exact decrease of centered ridge loss for one target."""
    ids = []
    residual, variance = h, g.diag()
    for _ in range(8):
        gains = residual.square() / variance
        gains[ids] = -1
        ids.append(int(gains.argmax()))
        cols = g[:, ids]
        projector = torch.linalg.solve(cols[ids], cols.T).T
        variance = g.diag() - (projector * cols).sum(1)
        residual = h - projector @ h[ids]
    return ids


@torch.no_grad()
def main():
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    model, meta = restore("medium-free")
    reference = json.loads(TARGET.read_bytes())["models"]["medium-free"]
    assert meta["sha256"] == reference["sha256"] and meta["width_per_side"] == 356
    x, y = fit_sample()
    raw = torch.zeros((721, 721), device=DEVICE, dtype=torch.float64)
    for board, label in zip(x.split(BATCH), y.split(BATCH)):
        a = torch.cat((model.encoder(board), label, torch.ones_like(label[:, :1])), 1).double()
        raw += a.T @ a
    raw = raw.cpu()
    mean = raw[-1, :-1] / FIT
    gram = raw[:-1, :-1] - FIT * torch.outer(mean, mean)
    g, h = gram[:712, :712], gram[:712, 712:]
    g.diagonal().add_(RIDGE)
    order = [choose(g, column) for column in h.T]
    weights = {k: torch.zeros_like(h) for k in (1, 4, 8)}
    for k, w in weights.items():
        for j, ranked in enumerate(order):
            ids = ranked[:k]
            w[ids, j] = torch.linalg.solve(g[ids][:, ids], h[ids, j])
    weights[712] = torch.linalg.solve(g, h)
    w = torch.cat(list(weights.values()), 1).to(DEVICE)
    mu, null = mean[:712].to(DEVICE), mean[712:].to(DEVICE)
    x, y, ids = dataset(0, 4)
    assert len(ids) == 106199
    predictions = torch.cat([(model.encoder(x[i]).double() - mu) @ w for i in ids.split(BATCH)])
    truth = y[ids, 1:].double()
    denom = (truth - null).square().view(-1, 4, 2).sum((0, 2))
    results = {}
    for k, values in zip(weights, predictions.split(8, 1)):
        pred = values + null
        r2 = 1 - (pred - truth).square().view(-1, 4, 2).sum((0, 2)) / denom
        results[k] = dict(r2_vs_fit_mean=dict(zip(KEYS, r2.tolist())), macro_r2=r2.mean().item(),
                          mae=concept_scores(pred, truth))
        print(k, results[k])
    for key, expected in reference["probes"]["all"]["r2_vs_fit_mean"].items():
        assert abs(results[712]["r2_vs_fit_mean"][key] - expected) < 1e-6
    names = [f"{key}_{side}" for key in KEYS for side in ("mover", "opponent")]
    report = dict(model="medium-free", sha256=meta["sha256"], fit_positions=FIT,
                  validation_boards=len(ids), validation_games=2000, ridge=RIDGE,
                  method="Frozen activations. Forward ridge selection and fitting on the scale_ablation "
                         "training sample separately for each concept and side. R² pools both sides relative "
                         "to each target's fit mean. This tests linear readability of existing units.",
                  indexing="Zero-based. Mover view 0–355, opponent view 356–711.",
                  ranked_units=dict(zip(names, order)), units_per_output=results)
    TARGET.with_name("sparse.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
