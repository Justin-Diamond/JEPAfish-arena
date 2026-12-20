"""Frozen value-head intervention on every validation start. No search or training."""
import json

from test_named import NET, positions
import numpy as np
import torch

from prepare import encode
from scale import DEST, DEVICE, ROOT, Scaled, dataset, digest
from scale_ablation import BATCH, KEYS, fit_sample, restore

OUT = ROOT / "runs/named/compare.json"


def check_labels(x, y):
    offsets = []
    n = 0
    for s in range(4):
        with np.load(ROOT / f"data/shard{s:03}.npz") as data:
            count = len(data["valid"])
        offsets.extend(n + np.linspace(0, count-1, 32, dtype=int))
        n += count
    assert n == len(x)
    for board, i in zip(positions(), offsets, strict=True):
        features, labels = encode(board)
        other = np.array(features)
        if not board.turn:
            other = np.where(other == 768, 768, ((other + 384) % 768) ^ 56)
        np.testing.assert_array_equal(other, x[i, 0].cpu().numpy())
        pairs = np.array(labels).reshape(4, 2)
        if not board.turn:
            pairs = pairs[:, ::-1]
        np.testing.assert_allclose(pairs.ravel(), y[i, 1:].cpu().numpy(), rtol=0, atol=1e-7)
    return len(offsets)


def stats(a):
    a = a.double().flatten().cpu()
    mag = a.abs()
    return dict(mean=a.mean().item(), mean_abs=mag.mean().item(), median_abs=mag.median().item(),
                p90_abs=mag.quantile(.90).item(), max_abs=mag.max().item())


def value(pred, target):
    return dict(error_cp=stats((pred-target)*100),
                sigmoid_mse=((torch.sigmoid(pred/2)-torch.sigmoid(target/2))**2).mean().item())


def concepts(pred, truth, null):
    rows = {}
    for i, k in enumerate(KEYS):
        ids = slice(2*i, 2*i+2)
        err = pred[:, ids]-truth[:, ids]
        r2 = 1-err.square().sum()/(truth[:, ids]-null[ids]).square().sum()
        rows[k] = dict(r2_vs_fit_mean=r2.item(), **stats((40 if i == 0 else 100)*err))
    return rows


@torch.no_grad()
def main():
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    meta = json.loads(NET.with_suffix(".json").read_bytes())
    assert digest(NET) == meta["sha256"]
    named = Scaled(356, True)
    raw = torch.from_numpy(np.fromfile(NET, dtype="<f4"))
    n = 0
    for p in [*named.encoder.parameters(), *named.head.parameters()]:
        p.copy_(raw[n:n+p.numel()].view_as(p))
        n += p.numel()
    assert len(raw) == n == 280181
    named.eval().requires_grad_(False).to(DEVICE)
    control, cm = restore("medium-free")
    assert cm["sha256"] == meta["control_sha256"]
    null = fit_sample()[1].double().mean(0)
    x, y, idx = dataset(0, 4)
    assert len(idx) == 106199
    x, y = x[idx], y[idx].double()
    checks = check_labels(x, y)
    slots = [i+j for i in range(252, 256) for j in (0, 356)]
    w = named.head.weight[0, slots].double() * 100
    truth = y[:, 1:]
    rows, base, substituted = [], [], []
    for boards, labels in zip(x.split(BATCH), truth.split(BATCH)):
        z = named.encoder(boards)
        named_out = named.head(z)
        torch.testing.assert_close(named_out[:, 1:], z[:, slots], atol=0, rtol=0)
        rows.append(named_out)
        base.append(control.head(control.encoder(boards)))
        z[:, slots] = labels.float()
        substituted.append(named.head(z))
    named_out, baseline, swapped = [torch.cat(a).double() for a in (rows, base, substituted)]
    assert torch.equal(swapped[:, 1:], truth)
    terms = (named_out[:, 1:] * w).view(-1, 4, 2).sum(2)
    exact = (truth * w).view(-1, 4, 2).sum(2)
    delta = exact - terms
    shift = delta.sum(1)
    adjusted = named_out[:, 0] + shift/100
    residual = ((swapped[:, 0]-adjusted)*100).abs().max().item()
    assert residual < .002
    per_concept = {}
    for i, k in enumerate(KEYS):
        per_concept[k] = dict(named_cp=stats(terms[:, i]), exact_cp=stats(exact[:, i]),
                              shift_cp=stats(delta[:, i]), exact_only=value(named_out[:, 0]+delta[:, i]/100, y[:, 0]))
    readings = dict(medium_free=baseline[:, 1:], named=named_out[:, 1:], deterministic=truth)
    vals = dict(medium_free=baseline[:, 0], named=named_out[:, 0], substituted=adjusted)
    scores = {k:value(v, y[:, 0]) for k, v in vals.items()}
    for k, entry in (("medium_free", cm), ("named", meta)):
        assert abs(scores[k]["error_cp"]["mean_abs"]-entry["metrics"]["mae_pawns"]*100) < .001
    report = dict(sha256=meta["sha256"], control_sha256=cm["sha256"], validation_games=2000,
                  validation_positions=len(idx), formula_checks=checks, max_recompute_delta_cp=residual,
                  exact_labels_outside_0_1=int(((truth < 0) | (truth > 1)).sum()),
                  method="Replace only eight named channels with the exact prepare.encode targets. "
                         "Keep all other activations, value coefficients and bias fixed. No search, "
                         "rule blend, centipawn rounding or refit. The deterministic readouts are the labels.",
                  units="Mover-relative raw neural centipawns. Error is prediction minus label. "
                        "Shifts are substituted minus intact. Terms measure direct linear paths only. "
                        "Concept errors use material in pawns, others in 0–100 points. R² is pooled "
                        "over both sides relative to the scale_ablation fit-sample means.",
                  values=scores, concepts={k:concepts(v, truth, null) for k,v in readings.items()},
                  terms=per_concept, total_named_cp=stats(terms.sum(1)), total_exact_cp=stats(exact.sum(1)),
                  shift_cp=stats(shift), fraction_shift_ge_10cp=(shift.abs()>=10).double().mean().item())
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")
    print("Value", scores)
    print("Shift", report["shift_cp"])
    print("Concepts", report["concepts"])


if __name__ == "__main__":
    main()
