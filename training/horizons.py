"""Train matched horizon predictors on the frozen HQ network."""

import json
from pathlib import Path

import torch
import torch.nn.functional as F
from refine import load
from train import DEVICE, Model, batches, dataset, save_bin

SOURCE = "hq-jepa"
HORIZONS = (2, 4, 8)
RATES = (0.001, 0.0006, 0.0003)
BATCH = 4096
SEED = 42
CONCEPTS = ("Material", "Space", "Activity", "King safety")
SCALES = (40, 100, 100, 100)


def matched(data):
    x, y, ids = data
    # prepare.py stores sorted starts that have four further plies. Five
    # consecutive starts guarantee eight further plies within the same game.
    if not (ids[1:] > ids[:-1]).all():
        raise ValueError("Expected strictly increasing four-ply index")
    starts = ids[:-4][ids[4:] == ids[:-4] + 4]
    if not len(starts) or starts[-1] + 8 >= len(x):
        raise ValueError("Invalid eight-ply starts")
    return x, y, starts


def fit(model, data, horizon):
    # Reset both initialization and shuffle order. The HQ predictor was
    # pretrained for four plies, so reuse only the encoder and readouts.
    torch.manual_seed(SEED)
    model.predictor = Model().predictor.to(DEVICE)
    opt = torch.optim.AdamW(model.predictor.parameters(), lr=RATES[0])
    for epoch, rate in enumerate(RATES, 1):
        opt.param_groups[0]["lr"] = rate
        for x, y, i in batches(data, epoch, BATCH):
            future = i + horizon
            prediction = model.forecast(model.encoder(x[i]))
            out = model.head(prediction)
            latent = F.mse_loss(prediction, model.encoder(x[future]))
            concept = F.smooth_l1_loss(out[:, 1:], y[future, 1:], beta=0.04)
            value = F.mse_loss(torch.sigmoid(out[:, 0] / 2), torch.sigmoid(y[future, 0] / 2))
            opt.zero_grad(set_to_none=True)
            (latent + concept + value).backward()
            opt.step()
            del x, y, i
        print(f"{horizon} plies, epoch {epoch}/{len(RATES)}", flush=True)


@torch.no_grad()
def evaluate(model, data, horizon):
    x, y, ids = data
    records = []
    for i in ids.split(BATCH):
        now = model.encoder(x[i])
        future = model.encoder(x[i + horizon])
        target = y[i + horizon, 1:]
        errors = []
        for z in (now, model.forecast(now)):
            latent = (z - future).square().mean(1, keepdim=True)
            mae = (model.head(z)[:, 1:] - target).abs().reshape(-1, 4, 2).mean(2)
            errors.append(torch.cat((latent, mae.mean(1, keepdim=True), mae), 1))
        records.append(torch.stack(errors, dim=1))
    current, forecast = torch.cat(records).double().mean(0).tolist()
    metrics = {}
    names = ("latent_mse", "normalized_concept_mae", *CONCEPTS)
    for name, scale, base, pred in zip(names, (1, 1, *SCALES), current, forecast):
        metrics[name] = {
            "persistence": base * scale,
            "forecast": pred * scale,
            "gain_percent": 100 * (1 - pred / base),
        }
    return metrics


def run(horizons=HORIZONS, output="models/horizons.json", *, source=SOURCE, shards=100, prefix=""):
    model = load(source).requires_grad_(False)
    train = matched(dataset(4, shards))
    valid = matched(dataset(0, 4))
    metrics = {}
    stats = {
        "source": source,
        "device": DEVICE,
        "seed": SEED,
        "fresh_predictor": True,
        "frozen_encoder_and_readouts": True,
        "learning_rates": RATES,
        "batch": BATCH,
        "training_positions": len(train[2]),
        "validation_positions": len(valid[2]),
        "concept_mae_scales": dict(zip(CONCEPTS, SCALES)),
        "horizons": metrics,
    }
    print("Matched train/validation counts", len(train[2]), len(valid[2]), flush=True)
    for h in horizons:
        fit(model, train, h)
        metrics[h] = evaluate(model, valid, h)
        save_bin(Path(f"models/{prefix}horizon{h}.pred"), model.predictor.parameters())
        print(h, metrics[h]["normalized_concept_mae"], flush=True)
    Path(output).write_text(json.dumps(stats, indent=2, allow_nan=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--six",
        action="store_true",
        help="Train only the six-ply head and save metrics separately",
    )
    parser.add_argument("--large", action="store_true", help="Fit 4/6/8 on all eligible starts in shards 4–599")
    args = parser.parse_args()
    if args.large:
        horizons = (4, 6, 8)
        run(horizons, "models/large-horizons.json", source="large-jepa", shards=600, prefix="large-")
        heads = [Path(f"models/large-horizon{h}.pred").read_bytes() for h in horizons]
        net = Path("models/large-jepa.nnue").read_bytes()
        assert len(net) == 201481 * 4 and all(len(w) == 66112 * 4 for w in heads)
        Path("models/large-fish.nnue.pred").write_bytes(b"".join(heads))
        Path("models/large-fish.nnue").write_bytes(net)
    elif args.six:
        run((6,), "models/horizon6.json")
    else:
        run()
