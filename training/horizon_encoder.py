"""Train a small 712-output spatial encoder for use at selected search nodes."""
import json
from pathlib import Path
from types import SimpleNamespace
import time
import torch
from torch import nn
from train import DEVICE, Model, dataset, fit, evaluate, save_bin
from wide import Grid, ROOT, digest

OUT = ROOT / "models/horizon"
SOURCE = OUT/"grid712.bin"


def make():
    torch.manual_seed(42)
    model = Model()
    model.encoder = Grid(712)
    model.head = nn.Linear(712,9)
    model.predictor = nn.Sequential(nn.Linear(712,64), nn.ReLU(), nn.Linear(64,712))
    with torch.no_grad():
        model.predictor[-1].weight.mul_(.1)
        model.predictor[-1].bias.zero_()
    return model.to(DEVICE)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    start=time.monotonic()
    train, valid = dataset(4,100), dataset(0,4)
    assert (len(train[2]),len(valid[2]))==(2583267,106199)
    model=make()
    print("Starting CNN 712",DEVICE,flush=True)
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True)
    fit(model, train, valid, "jepa", args, 7)
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32=False
    metrics=evaluate(model,valid,True)
    params=[*model.encoder.parameters(),*model.head.parameters()]
    save_bin(SOURCE, params)
    (OUT/"grid712.jpc").write_bytes(b"JPWIDE03"+SOURCE.read_bytes())
    save_bin(OUT/"grid712.predictor",model.predictor.parameters())
    stats=dict(training_games=48000,validation_games=2000,training_positions=len(train[2]),
               validation_positions=len(valid[2]),seed=42,epochs=7,horizon=4,latent_width=712,
               training="4-ply JEPA + current concepts and value. Frozen before ordering training.",
               parameters=sum(p.numel() for p in params),sha256=digest(SOURCE),
               predictor_sha256=digest(OUT/"grid712.predictor"),metrics=metrics,
               elapsed_s=round(time.monotonic()-start,2))
    assert stats["parameters"]*4 == SOURCE.stat().st_size == 805924+(712-512)*362*4
    SOURCE.with_suffix(".json").write_text(json.dumps(stats,indent=2)+"\n")
    print(stats,flush=True)
