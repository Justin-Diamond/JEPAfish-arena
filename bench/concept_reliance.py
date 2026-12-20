"""Neutralize each pair of Named 520 activations in the frozen value readout."""
import json
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "training"))
from named10 import OUT, EXTRA, KEYS, DEVICE, Scaled, dataset, digest


@torch.no_grad()
def main():
    meta = json.loads(OUT.with_suffix(".json").read_bytes())
    assert meta["sha256"] == digest(OUT)
    model = Scaled(260, False).eval().requires_grad_(False).to(DEVICE)
    raw = torch.from_numpy(np.fromfile(OUT, dtype="<f4"))
    offset = 0
    for p in [*model.encoder.parameters(), *model.head.parameters()]:
        p.copy_(raw[offset:offset+p.numel()].view_as(p))
        offset += p.numel()
    assert offset == len(raw) == meta["evaluator_parameters"]
    torch.set_float32_matmul_precision("highest")
    x, _, ids = dataset(4, 100)
    assert len(ids) == meta["training_positions"]
    total = torch.zeros(520, device=DEVICE, dtype=torch.float64)
    for i in ids.split(4096):
        total += model.encoder(x[i]).sum(0, dtype=torch.float64)
    means = (total / len(ids)).cpu()
    del x, ids, _
    x, y, ids = dataset(0, 4)
    assert len(ids) == meta["validation_positions"]
    z = torch.cat([model.encoder(x[i]) for i in ids.split(4096)]).cpu().double()
    weight = model.head.weight[0].cpu().double()*100
    bias = model.head.bias[0].item()*100
    intact = z @ weight + bias
    target = y[ids,0].cpu().double()*100
    error = (intact-target).abs()
    assert abs(error.mean().item()-meta["metrics"]["mae_pawns"]*100) < .001

    # Four excluded positions separate consecutive games in the valid-start indices.
    starts = np.r_[0, np.flatnonzero(np.diff(ids.cpu().numpy())>1)+1]
    assert len(starts) == 2000
    counts = np.diff(np.r_[starts, len(ids)])
    names = KEYS + EXTRA + ("all_six_added",)
    rows, changes = {}, []
    for name in names:
        keys = EXTRA if name == "all_six_added" else (name,)
        take = [i for k in keys for i in meta["named_terms"][k]["indices"]]
        shift = (means[take]-z[:,take]) @ weight[take]
        # Verify the algebraic shift against explicit replacement on a sample.
        check = z[:256].clone()
        check[:,take] = means[take]
        torch.testing.assert_close(check @ weight + bias, intact[:256]+shift[:256])
        after = (intact+shift-target).abs()
        delta = after-error
        changes.append(np.add.reduceat(delta.numpy(), starts))
        rows[name] = dict(indices=take, training_activation_means=means[take].tolist(),
                          mean_abs_shift_cp=shift.abs().mean().item(),
                          neutralized_mae_cp=after.mean().item(), mae_increase_cp=delta.mean().item())
    rng = np.random.default_rng(520)
    draws = rng.integers(len(starts), size=(2000,len(starts)), dtype=np.int32)
    sizes = counts[draws].sum(1)
    for name, change in zip(names,changes):
        row = rows[name]
        ci = np.quantile(change[draws].sum(1)/sizes,[.025,.975])
        row["mae_increase_95_cp"] = ci.tolist()
        print(name, *(round(v,6) for v in (row["mean_abs_shift_cp"],row["mae_increase_cp"],*ci)))
    report = dict(sha256=meta["sha256"], train_positions=meta["training_positions"],
                  validation_positions=len(ids), validation_games=len(starts), intact_mae_cp=error.mean().item(),
                  method="Replace the two post-clipping activations by their own training-set means from shards 4–99. "
                         "Compare directly with intact neural score on validation shards 0–3, before rounding, "
                         "rules or search. Target is the mover-relative annotation clipped to ±1400 cp. "
                         "Positive MAE increase favors intact. Percentile intervals from 2000 paired bootstrap "
                         "draws over whole validation games, seed 520. No multiple-comparison adjustment.",
                  caveat="Direct readout reliance only. Other channels can encode the same features. "
                         "This cannot identify the effect of training supervision, retraining or match Elo.",
                  results=rows)
    output = ROOT / "runs/single/reliance.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
