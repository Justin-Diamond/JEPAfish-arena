"""Learn move ordering by decoding the predicted change in a frozen JEPA encoder."""
from pathlib import Path
import hashlib
import json
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from train import DEVICE, Model, save_bin
from first_nnue import ROOT, BATCH, blocks, batches

RUN = ROOT / "runs/policy"
SRC = ROOT / "models/JEPAfish-v1.nnue"
BASE = ROOT / "models/JEPA-policy.nnue"
SIDE = Path(str(BASE) + ".policy")
SEED = 2400


def frozen():
    m = Model().eval().requires_grad_(False)
    a = torch.from_numpy(np.fromfile(SRC, dtype="<f4"))
    pos = 0
    for p in [*m.encoder.parameters(), *m.head.parameters()]:
        p.copy_(a[pos:pos+p.numel()].view_as(p))
        pos += p.numel()
    assert pos==len(a)
    return m.encoder.to(DEVICE)


def transitions(begin, end):
    # Same point of view on either side of the recorded move. Two changed
    # source squares indicate castling, which has no single-square label here.
    x, ids, _ = blocks(begin, end)
    keep, labels = [], []
    for i in ids.split(BATCH):
        def pieces(rows):
            a = torch.zeros((len(i), 65), device=DEVICE)
            return a.scatter_(1, torch.where(rows<384, rows%64, 64).long(), 1)[:, :64]
        change = pieces(x[i, 0]) - pieces(x[i+1, 1])
        valid = (change.abs().sum(1)==2) & (change.sum(1)==0)
        keep.append(i[valid])
        labels.append(torch.stack([change.argmax(1), change.argmin(1)], 1)[valid])
    return x, torch.cat(keep), torch.cat(labels)


@torch.no_grad()
def validate(enc, data, p):
    x, ids, labels = data
    totals = torch.zeros(7, device=DEVICE, dtype=torch.float64)
    for ind in torch.arange(len(ids),device=DEVICE).split(BATCH):
        i, y = ids[ind], labels[ind]
        z, goal = enc(x[i]), enc(x[i+2])
        diff = p[:3](z)
        logits = p[3](diff).view(-1, 2, 64)
        hit = logits.argmax(2)==y
        totals+=torch.stack([hit[:,0].sum(), hit[:,1].sum(), hit.all(1).sum(),
            F.cross_entropy(logits.flatten(0,1), y.flatten(), reduction="sum")/2,
            (goal-z).square().mean(1).sum(), (goal-z-diff).square().mean(1).sum(),
            ((logits.topk(5,2).indices==y.unsqueeze(2)).any(2).all(1)).sum()])
    keys = ["from_top1","to_top1","both_top1","cross_entropy","copy_mse","forecast_mse","both_in_top5"]
    return dict(zip(keys, (totals/len(ids)).tolist()))


def run(enc, train, valid, use_jepa):
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    p = nn.Sequential(nn.Linear(512,32), nn.ReLU(), nn.Linear(32,512), nn.Linear(512,128)).to(DEVICE)
    opt = torch.optim.AdamW(p.parameters(),lr=.002, fused=DEVICE=="cuda")
    with torch.no_grad():
        p[2].weight.mul_(.1)
        p[2].bias.zero_()
    x, ids, labels = train
    for epoch, lr in enumerate((.002,.002,.0015,.001,.0007,.0005,.0003,.0001)):
        opt.param_groups[0]["lr"]=lr
        for ind in batches(torch.arange(len(ids),device=DEVICE),SEED+epoch):
            i, y = ids[ind], labels[ind]
            z = enc(x[i])
            displacement = p[:3](z)
            logits = p[3](displacement)
            loss = F.cross_entropy(logits.reshape(-1,64), y.flatten())
            if use_jepa:
                loss = loss + 150 * F.mse_loss(z + displacement, enc(x[i+2]))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        print(use_jepa, epoch+1, float(loss.detach()), flush=True)
    p.eval().requires_grad_(False)
    torch.set_float32_matmul_precision("highest")
    metrics=validate(enc, valid, p)
    save_bin(RUN/("joint.bin" if use_jepa else "direct.bin"), p.parameters())
    # The two final maps are linear. Compose them for real-time play.
    w = p[3].weight @ p[2].weight
    b = p[3].weight @ p[2].bias + p[3].bias
    z = enc(valid[0][valid[1][:4096]])
    err = float((F.linear(p[:2](z),w,b)-p(z)).abs().max())
    assert err < .001
    print(use_jepa, metrics, err, flush=True)
    return [p[0].weight,p[0].bias,w,b],dict(**metrics,fold_max_error=err)


if __name__=="__main__":
    RUN.mkdir(exist_ok=True,parents=True)
    enc=frozen()
    train, valid = transitions(4,100), transitions(0,4)
    meta=dict(seed=SEED, training_games=48000, validation_games=2000,
              train_moves=len(train[1]), validation_moves=len(valid[1]), latent_horizon=2,
              weight=150, epochs=8, base=SRC.name, hidden=32, policy_floats=20640)
    print(meta,flush=True)
    params=[]
    for k in ("policy","directpolicy"):
        out, meta[k]=run(enc,train,valid,k=="policy")
        params.extend(out)
    BASE.write_bytes(SRC.read_bytes())
    save_bin(SIDE, params)
    assert SIDE.stat().st_size==2*20640*4
    meta["sha256"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE,SIDE)}
    BASE.with_suffix(".json").write_text(json.dumps(meta,indent=2)+"\n", encoding="utf8")
