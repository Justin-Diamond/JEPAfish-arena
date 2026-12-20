"""Parameter-matched CNN for the 48k NNUE study. Uses the original NNUE losses."""
import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import time

import numpy as np
import torch
from torch import nn

from conv_pilot import board
from train import DEVICE, Model, dataset, fit, evaluate, save_bin

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"models/conv-wide"


class NamedHead(nn.Module):
    """Train a value from all channels. Concept outputs ARE the last eight channels."""
    def __init__(self, head):
        super().__init__()
        self.in_features = head.in_features
        self.weight = nn.Parameter(head.weight[:1].detach().clone())
        self.bias = nn.Parameter(head.bias[:1].detach().clone())

    def forward(self, z):
        value = nn.functional.linear(z, self.weight, self.bias)
        return torch.cat([value, z[:, -8:]], dim=1)

    def exported(self):
        # Keep the wire format and runtime unchanged. Eight fixed identity rows
        # select the named channels, without training duplicate concept heads.
        w = self.weight.new_zeros(9, self.in_features)
        w[:1] = self.weight
        w[1:, -8:] = torch.eye(8, device=w.device)
        return [w, nn.functional.pad(self.bias, (0,8))]


class Grid(nn.Module):
    def __init__(self, width=512):
        super().__init__()
        self.spatial = nn.Sequential(
            nn.Conv2d(12,16,3,padding=1), nn.ReLU(),
            nn.Conv2d(16,86,3,stride=2,padding=1), nn.ReLU(),
            nn.Conv2d(86,22,1), nn.ReLU()
        ).to(memory_format=torch.channels_last)
        self.projection = nn.Linear(352,width)
        assert sum(p.numel() for p in self.parameters())==196864+(width-512)*353

    def forward(self, pieces):
        return self.projection(self.spatial(board(pieces)).flatten(1)).clamp(0,1)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@torch.no_grad()
def write(name, m, stats):
    dest=OUT/(name+".jpc")
    outputs = m.head.exported() if isinstance(m.head, NamedHead) else m.head.parameters()
    arrays=[*m.encoder.parameters(), *outputs]
    assert all(torch.isfinite(a).all() for a in arrays)
    width = m.head.in_features
    magic = {512:b"JPWIDE01",544:b"JPWIDE02"}[width]
    raw=magic+b"".join(a.detach().cpu().numpy().astype("<f4").tobytes() for a in arrays)
    assert len(raw)==805932+(width-512)*362*4
    dest.write_bytes(raw)
    stats["sha256"]=digest(dest)
    if name!="direct":
        pred=OUT/(name+".predictor")
        save_bin(pred,m.predictor.parameters())
        stats["predictor_sha256"]=digest(pred)
    dest.with_suffix(".json").write_text(json.dumps(stats,indent=2,allow_nan=False)+"\n",encoding="utf8")


def main(names):
    OUT.mkdir(exist_ok=True, parents=True)
    train=dataset(4,100)
    valid=dataset(0,4)
    assert len(train[2])==2583267 and len(valid[2])==106199
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True)
    for name in names:
        start=time.monotonic()
        torch.manual_seed(42)
        model=Model()
        width=544 if name in ("extra","capacity","named") else 512
        model.encoder=Grid(width)
        if width==544:
            model.head=nn.Linear(width,9)
            model.predictor=nn.Sequential(nn.Linear(width,64),nn.ReLU(),nn.Linear(64,width))
            with torch.no_grad():
                model.predictor[-1].weight.mul_(.1)
                model.predictor[-1].bias.zero_()
            model.extra=nn.Linear(32,8)
            if name=="named":
                # Start within the linear part of the clipped activation, leaving
                # the other 536 channels, value row, predictor and RNG unchanged.
                with torch.no_grad():
                    model.encoder.projection.bias[-8:].fill_(.5)
                model.head=NamedHead(model.head)
                del model.extra
        args.extra_targets=None
        if name=="extra":
            raw=np.load(ROOT/"runs/wide/extra-train.npy")
            assert raw.shape==(len(train[0]),8)
            args.extra_targets=torch.from_numpy(raw).to(device=DEVICE,dtype=torch.float32)
        model.to(DEVICE)
        print(name,DEVICE, "starting",flush=True)
        metrics=fit(model,train,valid,"baseline" if name=="direct" else "jepa",args,7)
        torch.set_float32_matmul_precision("highest")
        torch.backends.cudnn.allow_tf32=False
        accurate=evaluate(model,valid,name!="direct")
        if name=="extra":
            save_bin(OUT/"extra.readout",model.extra.parameters())
        torch.backends.cudnn.allow_tf32=True
        torch.set_float32_matmul_precision("high")
        meta=dict(kind=name,seed=42,epochs=7,training_games=48000,validation_games=2000,
                  training_positions=len(train[2]),validation_positions=len(valid[2]),
                  device=DEVICE,latent_width=width,encoder_parameters=sum(p.numel() for p in model.encoder.parameters()),
                  evaluator_parameters=sum(p.numel() for p in [*model.encoder.parameters(),*model.head.parameters()]),
                  training_only_predictor_parameters=sum(p.numel() for p in model.predictor.parameters()) if name!="direct" else 0,
                  extra_labels=(name=="extra"),extra_training_head=264 if name=="extra" else 0,
                  horizon=4 if name!="direct" else None,metrics=accurate,
                  training_metrics=metrics,elapsed_s=round(time.monotonic()-start,2))
        if name=="named":
            meta.update(named_channels=["material", "space", "activity", "king_safety"],
                        channel_order="z[536:544], each pair mover then opponent",
                        unlabeled_channels=536, additional_unlabeled_channels=24,
                        named_initial_bias=.5, fixed_selector_entries=8*(width+1),
                        stored_evaluator_floats=meta["evaluator_parameters"]+8*(width+1))
        write(name,model,meta)
        print(name,meta,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("models",nargs="*",default=["jepa","direct"])
    cli=parser.parse_args()
    assert all(s in {"jepa","direct","capacity","extra","named"} for s in cli.models)
    main(cli.models)
