"""Width-controlled 48k training. No live forecast or policy in this evaluator test."""
from argparse import ArgumentParser
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace
import time

import torch
from torch import nn
from torch.nn import functional as F

from train import DEVICE, Model, dataset, evaluate, fit, save_bin

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "models/scale"
SEED = 42
EPOCHS = 7
WIDTHS = {"small":256, "medium":356, "large":456}
NAMES = ("large-baseline", "large-jepa", "large-free", "small-baseline", "small-jepa",
         "medium-free", "medium-baseline")


class OrderedData:
    """Give every condition identical batches regardless of width and mask draws."""
    def __init__(self, data):
        self.x, self.y, self.idx = data
        self.count = len(self.idx)

    def steps(self, batch):
        return math.ceil(self.count / batch)

    def batches(self, epoch, batch):
        g = torch.Generator(device=DEVICE).manual_seed(SEED + epoch)
        for ids in self.idx[torch.randperm(self.count, generator=g, device=DEVICE)].split(batch):
            yield self.x, self.y, ids


class Accumulator(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.feature = nn.Parameter(torch.randn(768, width) * .028)
        self.bias = nn.Parameter(torch.full((width,), .09))

    def forward(self, x):
        a = self.bias.new_zeros((len(x)*2, 769))
        a.scatter_(1, x.reshape(-1, 32).long(), 1.)
        return (a[:, :768] @ self.feature + self.bias).clamp(0,1).reshape(len(x),-1)


class Readout(nn.Linear):
    def __init__(self, width, isolate):
        super().__init__(2*width, 9)
        self.isolate = isolate

    def forward(self, z):
        if self.isolate:
            # The value and all eight concept outputs can learn to USE the extra
            # channels, but they cannot update any of the new feature columns.
            views = z.reshape(len(z),2,-1)
            z = torch.cat((views[:,:,:256], views[:,:,256:].detach()), 2).flatten(1)
        return F.linear(z, self.weight, self.bias)


class Scaled(Model):
    def __init__(self, width, isolate=False):
        nn.Module.__init__(self)
        self.encoder = Accumulator(width)
        self.head = Readout(width, isolate)
        self.predictor = nn.Sequential(nn.Linear(2*width,64), nn.ReLU(), nn.Linear(64,2*width))
        with torch.no_grad():
            self.predictor[-1].weight.mul_(.1)
            self.predictor[-1].bias.zero_()


def check_masks(width):
    for isolate in (True,False):
        m = Scaled(width,isolate)
        z = torch.full((3,2*width),.41,requires_grad=True)
        m.head(z).sum().backward()
        grad = z.grad.view(3,2,-1)
        assert (grad[:,:,:256].abs().sum()>0)
        assert (grad[:,:,256:].count_nonzero()==0).item() == isolate
        assert m.head.weight.grad.view(9,2,-1)[:,:,256:].count_nonzero()==18*(width-256)
        z.grad = None
        (m.forecast(z)**2).mean().backward()
        assert z.grad.view(3,2,-1)[:,:,256:].count_nonzero()==6*(width-256)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def fit_one(name, train, valid):
    width = WIDTHS[name.split("-")[0]]
    isolate = name.endswith("-free")
    predictive = not name.endswith("-baseline")
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    model = Scaled(width,isolate).to(DEVICE)
    path = DEST / (name+".nnue")
    ini = hashlib.sha256(b"".join(x.detach().cpu().numpy().tobytes() for x in model.parameters())).hexdigest()
    start = time.monotonic()
    args = SimpleNamespace(batch=4096, weight=4., best=False, match_jepa_rng=True)
    print(name,DEVICE,ini,flush=True)
    fit(model,train,valid,"jepa" if predictive else "baseline",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    metrics = evaluate(model,valid,predictive)
    save_bin(path,[*model.encoder.parameters(),*model.head.parameters()])
    params = width*(769+2*9)+9
    assert path.stat().st_size == params*4
    info = dict(kind=name,seed=SEED,batch=args.batch,epochs=EPOCHS,training_games=48000,
                validation_games=2000,training_positions=train.count,validation_positions=len(valid[2]),
                width_per_side=width,evaluator_parameters=params,unlabeled_per_side=width-256 if isolate else 0,
                mask_fraction=.12 if predictive else 0,temporal_weight=4 if predictive else 0,
                horizon=4 if predictive else None,training_only_predictor_parameters=0,initial_sha256=ini,
                sha256=digest(path),metrics=metrics,device=DEVICE,elapsed_s=round(time.monotonic()-start,2))
    if predictive:
        predictor = path.with_suffix(".predictor")
        save_bin(predictor,model.predictor.parameters())
        info.update(training_only_predictor_parameters=predictor.stat().st_size//4,predictor_sha256=digest(predictor))
    if width>256:
        with torch.no_grad():
            x,y,ix = valid
            features = torch.cat([model.encoder(x[i]) for i in ix.split(2048)]).view(-1,2,width)[:,:,256:]
            info["additional_feature_sd"] = features.std(0).mean().item()
            info["nearly_constant_fraction"] = (features.std(0)<.001).float().mean().item()
    path.with_suffix(".json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Exported",name,params,metrics,flush=True)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("models",nargs="*",default=list(NAMES))
    opts=cli.parse_args()
    assert all(name in NAMES for name in opts.models)
    for width in (356,456):
        check_masks(width)
    DEST.mkdir(parents=True,exist_ok=True)
    data=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert data.count==2583267 and len(valid[2])==106199
    for name in opts.models:
        fit_one(name,data,valid)
