"""Fine-tune only the forecast module, keeping the JEPA evaluator byte-identical."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from train import DEVICE, Model, dataset, evaluate, save_bin, structural_data


def load(name):
    model = Model().to(DEVICE)
    for suffix, params in [
        ("", [*model.encoder.parameters(), *model.head.parameters()]),
        (".pred", list(model.predictor.parameters())),
    ]:
        data = np.fromfile("models/" + name + ".nnue" + suffix, dtype="<f4")
        for p in params:
            n = p.numel()
            with torch.no_grad():
                p.copy_(torch.from_numpy(data[:n].reshape(p.shape)))
            data = data[n:]
        assert len(data) == 0
    return model


def tune(structural=False):
    torch.manual_seed(42)
    source = "structural-jepa" if structural else "jepa"
    model = load(source)
    model.encoder.requires_grad_(False)
    model.head.requires_grad_(False)
    x, y, ids = dataset(4, 100)
    val = dataset(0, 4)
    if structural:
        x, y, ids = structural_data((x, y, ids))
        val = structural_data(val)
    opt = torch.optim.AdamW(model.predictor.parameters(), lr=0.001)
    for epoch in range(4):
        opt.param_groups[0]["lr"] = [0.001, 0.0006, 0.0003, 0.0001][epoch]
        for i in ids[torch.randperm(len(ids), device=DEVICE)].split(4096):
            z = model.encoder(x[i])
            prediction = model.forecast(z)
            out = model.head(prediction)
            future = model.encoder(x[i + 4])
            # No dropout at this stage. Fit the actual deployment task.
            latent = F.mse_loss(prediction, future)
            concept = F.smooth_l1_loss(out[:, 1:], y[i + 4, 1:], beta=0.04)
            # Keep the value forecast aligned with outcomes of played continuations.
            value = F.mse_loss(
                torch.sigmoid(out[:, 0] / 2), torch.sigmoid(y[i + 4, 0] / 2)
            )
            loss = latent + concept + value
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        stats = evaluate(model, val, True, structural)
        print(epoch + 1, stats, flush=True)
    if structural:
        meta_path = Path("models/structural-jepa.json")
        meta = json.loads(meta_path.read_text())
        meta.setdefault("before_refinement", meta["metrics"])
        meta["metrics"] = stats
        meta["predictor_epochs"] = meta.get("predictor_epochs", 0) + 4
        save_bin(Path("models/structural-jepa.nnue.pred"), model.predictor.parameters())
        meta_path.write_text(json.dumps(meta, indent=2))
        return
    base = Path("models/jepa.nnue")
    Path("models/refined.nnue").write_bytes(base.read_bytes())
    save_bin(Path("models/refined.nnue.pred"), model.predictor.parameters())
    Path("models/refined.json").write_text(
        json.dumps(
            {
                "source": "jepa",
                "frozen_evaluator": True,
                "predictor_epochs": 4,
                "metrics": stats,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--structural",
        action="store_true",
        help="Refine the structural-jepa forecast in place",
    )
    tune(parser.parse_args().structural)
