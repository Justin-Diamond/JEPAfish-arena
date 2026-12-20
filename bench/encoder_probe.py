"""Compare frozen encoders with the same linear concept probes on the JEPA-first split."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "training"))
from first_nnue import BATCH, DEVICE, Encoder, NAMES, RUN, blocks, digest


def load(name):
    data = (ROOT / "models" / (name + ".nnue")).read_bytes()
    if len(data) != 201481 * 4:
        raise ValueError(f"Wrong model size for {name}")
    # Exclude the value and concept rows. No model's original heads participate.
    w = torch.from_numpy(np.frombuffer(data, "<f4", count=768 * 256 + 256).copy())
    enc = Encoder().eval().requires_grad_(False)
    enc.feature.copy_(w[:-256].reshape(768, 256))
    enc.bias.copy_(w[-256:])
    return enc.to(DEVICE), hashlib.sha256(data).hexdigest()


def design(enc, x):
    z = enc(x)
    return torch.cat([z, torch.ones_like(z[:, :1])], 1)


def fit(enc, train):
    # Same penalty, intercept, precision and batching as first_nnue.fit_concepts.
    # The three sets of eight ridge problems share one design matrix.
    x, ids, y = train
    gram = torch.zeros((513, 513), device=DEVICE, dtype=torch.float64)
    rhs = torch.zeros((513, 24), device=DEVICE, dtype=torch.float64)
    for i in ids.split(BATCH):
        a = design(enc, x[i])
        now, later = y[i], y[i + 4]  # an even horizon preserves perspective
        gram += (a.T @ a).double()
        rhs += (a.T @ torch.cat([now, later, later - now], 1)).double()
    reg = torch.eye(513, dtype=torch.float64, device=DEVICE) * .5
    reg[-1, -1] = 0
    return torch.linalg.solve(gram + reg, rhs).float()


def mae(error):
    per_side = error.reshape(-1, 4, 2).abs().double().mean(0).cpu()
    scaled = per_side * torch.tensor([40, 100, 100, 100])[:, None]
    return dict(zip(NAMES, scaled.mean(1).tolist()))


def evaluate(enc, w, valid):
    x, ids, y = valid
    weight, bias = w[:-1].T.contiguous(), w[-1]
    p = torch.cat([F.linear(enc(x[i]), weight, bias) for i in ids.split(BATCH)])
    now, later, change = p.split(8, 1)
    return dict(current=mae(now - y[ids]), future=mae(later - y[ids + 4]),
                change=mae(change - (y[ids + 4] - y[ids])),
                repeat_current_probe=mae(now - y[ids + 4]))


@torch.no_grad()
def main():
    torch.set_num_threads(1)
    torch.set_float32_matmul_precision("highest")
    train, valid = blocks(4, 100, True), blocks(0, 4, True)
    _, ids, y = valid
    result = dict(
        device=DEVICE, ridge=.5, horizon_plies=4, train_games=48000, train_positions=len(train[1]),
        validation_games=2000, validation_positions=len(ids), training_shards=[4, 99],
        validation_shards=[0, 3], zero_change_mae=mae(y[ids + 4] - y[ids]),
        metric="Mean absolute error across positions and sides. Material in pawns, others in points on a 0-100 scale.",
        method="All probes read the current frozen 512-dimensional representation alone. Future and change "
               "use the recorded continuation. Repeating the current probe predicts the future with its "
               "current output. Zero change uses the true current labels as the forecast.",
        scope="The validation games were held out of probe fitting but previously used for model evaluation "
              "and checkpoint selection. The benchmark and hybrid encoders at each scale received concept supervision. "
              "JEPA-first used 48,000 games and no encoder labels. Only the probes share training conditions.",
        models={})
    for name in ("JEPAfish-v1", "million-baseline", "jepa", "baseline", "JEPA-first"):
        enc, sha = load(name)
        key = digest(enc)
        w = fit(enc, train)
        scores = evaluate(enc, w, valid)
        if digest(enc) != key:
            raise ValueError("Encoder changed")
        result["models"][name] = dict(model_sha256=sha, encoder_sha256=key, **scores)
        print(name, scores, flush=True)
        if name == "JEPA-first":
            # The training script switches back to high precision after the ridge fit.
            # Reproduce that setting for the check only. Compare all models in full FP32.
            torch.set_float32_matmul_precision("high")
            check = evaluate(enc, w, valid)
            torch.set_float32_matmul_precision("highest")
    reference = json.loads((ROOT / "models/JEPA-first.json").read_bytes())
    first = result["models"]["JEPA-first"]
    if (first["encoder_sha256"] != reference["encoder_sha256"]
            or first["model_sha256"] != reference["sha256"]["JEPA-first.nnue"]
            or len(train[1]) != reference["positions"]
            or len(ids) != reference["horizons"]["4"]["positions"]):
        raise ValueError("JEPA-first weights or split differ from the reference")
    result["reference_check"] = dict(model="JEPA-first", precision="high", probe_precision="highest")
    for label, target in (("current", "current"), ("repeat_current_probe", "persistence")):
        expected = reference["horizons"]["4"][target]
        diff = max(abs(check[label][k] - expected[k]) for k in NAMES)
        if diff > .001:
            raise ValueError(f"JEPA-first {label} differs from the reference by {diff}")
        result["reference_check"][label + "_max_abs_difference"] = diff
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / "probe.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
