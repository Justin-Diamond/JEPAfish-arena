"""Matched linear probes. Use --named to compare the four original concept targets."""
import argparse
from pathlib import Path
import json
import time

import numpy as np
import torch
from torch import nn

from wide import DEVICE, OUT, ROOT, Grid, dataset, digest

RUN = ROOT / "runs/wide"
NAMES = ("doubled", "isolated", "passed", "exposed")
PRIMARY = ("material", "space", "activity", "king_safety")
RIDGE = .5
BATCH = 2048
FIT = 100_000


def sample(split, named=False):
    """Follow train.dataset valid IDs exactly, without bringing all 48k games onto the GPU."""
    training = split == "train"
    start, stop, count = (4, 100, 2583267) if training else (0, 4, 106199)
    chosen = np.linspace(0, count - 1, FIT, dtype=np.int64) if training else np.arange(count)
    extra = None if named else np.load(RUN / f"extra-{split}.npy", mmap_mode="r")
    rows = positions = 0
    xs, ys, labels = [], [], []
    for s in range(start, stop, 2):
        x, y, ids = dataset(s, s+2)
        lo, hi = np.searchsorted(chosen, [positions, positions + len(ids)])
        ix = ids[torch.from_numpy(chosen[lo:hi] - positions).to(DEVICE)]
        xs.append(x[ix])
        ys.append(y[ix, 0])
        labels.append(y[ix, 1:9] if named else torch.from_numpy(extra[rows + ix.cpu().numpy()]))
        rows += len(x)
        positions += len(ids)
        del x, y, ids
    assert positions == count and sum(map(len, xs)) == len(chosen)
    assert named or rows == len(extra)
    return torch.cat(xs), torch.cat(ys), torch.cat(labels).to(DEVICE)


def restore(path, layers, magic=b""):
    blob = path.read_bytes()
    if not blob.startswith(magic):
        raise ValueError(f"Unexpected header in {path.name}")
    raw = torch.from_numpy(np.frombuffer(blob, dtype="<f4", offset=len(magic)).copy())
    offset = 0
    for layer in layers:
        for p in layer.parameters():
            p.copy_(raw[offset:offset+p.numel()].view_as(p))
            offset += p.numel()
        layer.eval().requires_grad_(False).to(DEVICE)
    assert offset == len(raw) and torch.isfinite(raw).all()


def fit_probes(encoder, width, data, named):
    x, _, target = data
    moment = torch.zeros((width+9, width+9), device=DEVICE, dtype=torch.float64)
    for boards, y in zip(x.split(BATCH), target.split(BATCH)):
        z = encoder(boards)
        block = torch.cat([z, y, torch.ones_like(y[:, :1])], 1).double()
        moment += block.T @ block
    # Center on fit data only. Include a free intercept and penalize slopes equally.
    moment = moment.cpu()
    mean = moment[-1, :-1] / len(x)
    centered = moment[:-1, :-1] - len(x) * mean[:, None] * mean[None, :]
    subsets = {"first512": slice(0, 512)}
    if named:
        assert width == 544
        subsets = dict(first536=slice(0, 536), last8=slice(536, 544), all544=slice(0, 544))
    elif width == 544:
        subsets.update(last32=slice(512, 544), all544=slice(0, 544))
    fits = {}
    for name, sl in subsets.items():
        gram = centered[sl, sl].clone()
        gram.diagonal().add_(RIDGE)
        w = torch.linalg.solve(gram, centered[sl, width:])
        bias = mean[width:] - mean[sl] @ w
        fits[name] = sl, w.to(DEVICE), bias.to(DEVICE)
    return mean[:width].float().to(DEVICE), fits


def scores(pred, truth, train_mean, named=False):
    err = (pred - truth).reshape(-1, 4, 2)
    null = (train_mean - truth).reshape(-1, 4, 2)
    names = PRIMARY if named else NAMES
    mae = err.abs().mean((0, 2)) * err.new_tensor([40, 100, 100, 100] if named else [8, 8, 8, 16])
    r2 = 1 - err.square().sum((0, 2)) / null.square().sum((0, 2))
    return {"mae" if named else "mae_counts": dict(zip(names, mae.tolist())),
            "normalized_mae": err.abs().mean().item(),
            "r2_vs_train_mean": dict(zip(names, r2.tolist())),
            "macro_r2": r2.mean().item()}


def activation_report(z, head, fit_mean, labels, null, named):
    """Separate the actual linear value contribution from a decoder fitted after training."""
    weights = head.weight[0, -8:].double() * 100
    terms = z * weights
    centered = (z - fit_mean) * weights
    report = dict(
        units_dead_zero=int((z == 0).all(0).sum()),
        units_fixed_one=int((z == 1).all(0).sum()),
        channels_above_99pct_at_a_boundary=int((((z == 0) | (z == 1)).double().mean(0) > .99).sum()),
        zero_fraction=(z == 0).double().mean().item(),
        one_fraction=(z == 1).double().mean().item(),
        mean_net_cp=terms.sum(1).mean().item(),
        mean_abs_net_cp=terms.sum(1).abs().mean().item(),
        mean_abs_centered_net_cp=centered.sum(1).abs().mean().item(),
        channels=[])
    for j in range(8):
        a = z[:, j]
        stats = dict(index=536+j, mean=a.mean().item(), std=a.std(unbiased=False).item(),
                     zero_fraction=(a == 0).double().mean().item(),
                     one_fraction=(a == 1).double().mean().item(),
                     head_weight_cp=weights[j].item(),
                     mean_signed_cp=terms[:, j].mean().item(),
                     mean_abs_cp=terms[:, j].abs().mean().item(),
                     mean_abs_centered_cp=centered[:, j].abs().mean().item())
        if named:
            t = labels[:, j]
            scale = 40 if j < 2 else 100
            error = (a - t) * scale
            da, dt = a - a.mean(), t - t.mean()
            denom = (da.square().sum()*dt.square().sum()).sqrt().item()
            stats.update(
                concept=PRIMARY[j//2], side="opponent" if j % 2 else "mover",
                cp_per_unit=weights[j].item()/scale,
                true_zero_fraction=(t == 0).double().mean().item(),
                true_one_fraction=(t == 1).double().mean().item(),
                true_mean=t.mean().item()*scale,
                predicted_mean=a.mean().item()*scale,
                mae=error.abs().mean().item(),
                r2_vs_train_mean=1-((a-t).square().sum()/(t-null[j]).square().sum()).item(),
                pearson=(da*dt).sum().item()/denom if denom else None)
        report["channels"].append(stats)
    if named:
        paired = terms.view(-1, 4, 2).sum(2)
        report["mean_abs_concept_cp"] = dict(zip(PRIMARY, paired.abs().mean(0).tolist()))
        report["mean_signed_concept_cp"] = dict(zip(PRIMARY, paired.mean(0).tolist()))
        paired_centered = centered.view(-1, 4, 2).sum(2)
        report["mean_abs_centered_concept_cp"] = dict(zip(PRIMARY, paired_centered.abs().mean(0).tolist()))
    return report


def probe(name, train, valid, named=False):
    meta = json.loads((OUT / f"{name}.json").read_bytes())
    path = OUT / f"{name}.jpc"
    assert meta["sha256"] == digest(path)
    width = 512 if name == "jepa" else 544
    encoder, head = Grid(width), nn.Linear(width, 9)
    restore(path, [encoder, head], b"JPWIDE01" if width == 512 else b"JPWIDE02")
    if name == "named":
        # The native export uses exact selectors, so its eight displayed numbers
        # must be identical to the activations tested below without remapping.
        np.testing.assert_array_equal(head.weight[1:, -8:].cpu().numpy(), np.eye(8))
        assert not head.weight[1:, :-8].any() and not head.bias[1:].any()
        assert meta["named_channels"] == list(PRIMARY)
    mean, fits = fit_probes(encoder, width, train, named)
    predictions = {k: [] for k in fits}
    report = dict(sha256=meta["sha256"], width=width)
    if named:
        report["fit_mean_last32"] = mean[-32:].tolist()
    if name == "extra":
        aux = nn.Linear(32, 8)
        readout = OUT / "extra.readout"
        restore(readout, [aux])
        report["readout_sha256"] = digest(readout)
        predictions["actual_readout"] = []
    if named and name == "capacity":
        predictions["distributed_head"] = []
    outputs, channels, ablated = [], [], []
    k = 8 if named else 32
    for boards in valid[0].split(BATCH):
        z = encoder(boards)
        out = head(z)
        outputs.append(out[:, 0])
        if named and name == "capacity":
            predictions["distributed_head"].append(out[:, 1:9])
        for key, (sl, weights, bias) in fits.items():
            predictions[key].append(z[:, sl].double() @ weights + bias)
        if name == "extra":
            predictions["actual_readout"].append(aux(z[:, -32:]))
        if named:
            channels.append(z[:, -8:].clone())
        if width == 544:
            z[:, -k:] = mean[-k:]
            ablated.append(head(z)[:, 0])
    y = valid[1].double()
    out = torch.cat(outputs).double()
    mae = (y-out).abs().mean().item()
    assert abs(mae-meta["metrics"]["mae_pawns"]) < 1e-4, (name, mae, meta["metrics"])
    report["neural_mae_pawns"] = mae
    if ablated:
        modified = torch.cat(ablated).double()
        new_mae = (y-modified).abs().mean().item()
        report[f"last{k}_at_fit_mean"] = dict(neural_mae_pawns=new_mae, mae_increase_pawns=new_mae-mae,
                                               mean_abs_score_shift_cp=100*(out-modified).abs().mean().item())
    labels = valid[2].double()
    null = train[2].double().mean(0)
    report["probes"] = {k: scores(torch.cat(parts).double(), labels, null, named) for k, parts in predictions.items()}
    if named:
        z8 = torch.cat(channels).double()
        report["channel_stats"] = activation_report(z8, head, mean[-8:], labels, null, name == "named")
        centered = report["channel_stats"]["mean_abs_centered_net_cp"]
        assert abs(centered-report["last8_at_fit_mean"]["mean_abs_score_shift_cp"]) < 1e-4
        if name == "named":
            report["probes"]["actual_channels"] = scores(z8, labels, null, named)
        actual = report["probes"]["actual_channels" if name == "named" else "distributed_head"]
        for concept, key in zip(PRIMARY, ("material", "space", "activity", "safety")):
            assert abs(actual["mae"][concept] - meta["metrics"][key+"_mae"]) < .0001
        base, full = [report["probes"][k] for k in ("first536", "all544")]
        report["last8_incremental_r2"] = {k:full["r2_vs_train_mean"][k]-base["r2_vs_train_mean"][k]
                                           for k in PRIMARY}
    elif width == 544:
        partial, full = [report["probes"][k] for k in ("first512", "all544")]
        report["incremental_r2"] = {k:full["r2_vs_train_mean"][k]-partial["r2_vs_train_mean"][k]
                                    for k in NAMES}
    return report


@torch.no_grad()
def main(named=False):
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32 = False
    train, valid = sample("train", named), sample("valid", named)
    assert len(train[0]) == FIT and len(valid[0]) == 106199
    labels = valid[2].double()
    mean = train[2].double().mean(0)
    report = dict(
        device=DEVICE, ridge=RIDGE, fit_positions=FIT, validation_positions=len(labels),
        fit_shards=[4, 99], validation_shards=[0, 3],
        sampling="100,000 evenly spaced indices among 2,583,267 valid training starts. All valid validation starts.",
        method="Frozen FP32 encoders. FP64 ridge on unscaled activations, unpenalized intercept. No clipping of predictions.",
        units="MAE in pawn counts for doubled, isolated and passed, piece counts for exposed. Both sides pooled. Normalized MAE divides counts by 8, 8, 8 and 16.",
        r2="One minus summed squared error divided by squared error of the corresponding side's training-sample mean. Macro R² averages concepts equally.",
        sensitivity="Replace only the final 32 activations by per-channel fit-sample means before the frozen neural value head. No refitting or search.",
        interpretation="Decodability and sensitivity measure different things. A recoverable label need not drive the value. The auxiliary readout was trained on the full training split, unlike the matched probes. Validation games were previously used for model evaluation.",
        mean_predictor=scores(mean, labels, mean, named), models={})
    models = ("jepa", "capacity", "extra")
    if named:
        models = ("capacity", "named")
        report.update(
            units="Material MAE in pawns, space, activity and king safety in 0–100 points. Both sides pooled. Targets are exactly y[:, 1:9].",
            sensitivity="Replace only the last eight channels by per-channel fit-sample means before the frozen neural value head. No refitting or search.",
            channel_stats="Zero-based channels 536 to 543. Dead and fixed counts require exactly 0 and 1 respectively across all validation rows. Only named directly supervises the last eight channels.",
            value_contribution="Neural value head weight times activation, in centipawns from the mover's perspective. Centered contributions subtract the fit-sample activation mean. Net totals sum signed terms before taking absolute values. These exclude any separate piece-square rules and search.",
            interpretation="Compare distributed_head with actual_channels for native outputs. The matched linear probes each use 100,000 training positions. Earlier model evaluation used these same validation games. Readability and sensitivity cannot establish improved playing strength.")
    for name in models:
        deadline = time.monotonic() + 300
        while not (OUT/f"{name}.json").exists():
            if time.monotonic() > deadline:
                raise FileNotFoundError(f"Missing trained model {name}")
            time.sleep(2)
        result = probe(name, train, valid, named)
        report["models"][name] = result
        print(name, result["neural_mae_pawns"], result.get("last8_at_fit_mean" if named else "last32_at_fit_mean"), flush=True)
        for key, row in result["probes"].items():
            print(key, round(row["macro_r2"], 6), row["mae" if named else "mae_counts"], flush=True)
    if DEVICE == "cuda":
        report["peak_cuda_reserved_mib"] = torch.cuda.max_memory_reserved()/2**20
        print("Peak CUDA reserved MiB", report["peak_cuda_reserved_mib"])
    path = RUN / ("named-probe.json" if named else "probe.json")
    path.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--named", action="store_true")
    main(parser.parse_args().named)
