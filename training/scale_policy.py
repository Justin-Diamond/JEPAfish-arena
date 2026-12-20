"""Two-stage policy study. Train only on temporal prediction, freeze, then decode moves."""
from pathlib import Path
import hashlib
import json
import time

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from first_nnue import ROOT, BATCH, batches, blocks, digest
from move_policy import SRC, SEED, frozen, validate
from train import DEVICE, save_bin

OUT = ROOT/"models/scale"
LR = (.002, .002, .0015, .001, .0007, .0005, .0003, .0001)


def data(start, stop):
    x, ids, _ = blocks(start, stop)
    # Original valid starts omit four plies per game. A two-ply target also
    # permits the two immediately following starts, including any castling moves.
    ends = torch.cat([ids[:-1][ids[1:] != ids[:-1]+1], ids[-1:]])
    assert len(ends) == 500*(stop-start) and len(x) == len(ids)+4*len(ends)
    temporal = torch.cat([ids, ends+1, ends+2]).sort().values
    return x, temporal, ids


@torch.no_grad()
def moves(data):
    # Match move_policy.transitions on its original, four-ply-valid index set.
    x, _, ids = data
    keep, labels = [], []
    for i in ids.split(BATCH):
        def pieces(row):
            a = torch.zeros((len(i),65),device=DEVICE)
            return a.scatter_(1,torch.where(row<384,row%64,64).long(),1)[:,:64]
        change = pieces(x[i,0]) - pieces(x[i+1,1])
        valid = (change.abs().sum(1)==2) & (change.sum(1)==0)
        keep.append(i[valid])
        labels.append(torch.stack([change.argmax(1),change.argmin(1)],1)[valid])
    return x, torch.cat(keep), torch.cat(labels)


def network(width):
    torch.manual_seed(SEED)
    p = nn.Sequential(nn.Linear(512,width),nn.ReLU(),nn.Linear(width,512),nn.Linear(512,128)).to(DEVICE)
    with torch.no_grad():
        p[2].weight.mul_(.1)
        p[2].bias.zero_()
    return p


def fit(enc, p, data, stage):
    torch.set_float32_matmul_precision("high")
    x, ids, y = data
    p.requires_grad_(False)
    if stage == "temporal":
        p[:3].requires_grad_(True)
    elif stage == "decoder":
        p[3].requires_grad_(True)
    else:
        assert stage == "direct"
        p.requires_grad_(True)
    opt = torch.optim.AdamW([a for a in p.parameters() if a.requires_grad], lr=LR[0], fused=DEVICE=="cuda")
    steps = torch.arange(len(ids),device=DEVICE)
    history = []
    for epoch,lr in enumerate(LR):
        # The decoder alone learns on the small raw residual, with no gradient
        # through the displacement. Its larger step compensates for that scale.
        opt.param_groups[0]["lr"] = lr * (10 if stage=="decoder" else 1)
        total = torch.zeros((),device=DEVICE)
        for ind in batches(steps, SEED+epoch):
            i = ids[ind]
            z = enc(x[i])
            if stage == "temporal":
                loss = F.mse_loss(z + p[:3](z), enc(x[i+2]))
            else:
                loss = F.cross_entropy(p(z).view(-1,64), y[ind].flatten())
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += loss.detach()*len(i)
        history.append(float(total/len(ids)))
        print(p[0].out_features,stage,epoch+1,history[-1],round(time.monotonic()-START,1),flush=True)
    opt.zero_grad(set_to_none=True)
    p.eval().requires_grad_(False)
    torch.set_float32_matmul_precision("highest")
    return history


@torch.no_grad()
def temporal_metrics(enc, p, valid):
    x, ids, _ = valid
    sums = torch.zeros(2,device=DEVICE,dtype=torch.float64)
    for i in ids.split(BATCH):
        z = enc(x[i])
        change = enc(x[i+2])-z
        sums += torch.stack([change.square().sum(), (change-p[:3](z)).square().sum()])
    copy, predicted = (sums/(512*len(ids))).tolist()
    return dict(copy_mse=copy, forecast_mse=predicted)


@torch.no_grad()
def fold(enc, p, valid):
    torch.set_float32_matmul_precision("highest")
    metrics = validate(enc, valid, p)
    w = p[3].weight @ p[2].weight
    b = p[3].weight @ p[2].bias + p[3].bias
    z = enc(valid[0][valid[1][:BATCH]])
    err = float((F.linear(p[:2](z), w, b) - p(z)).abs().max())
    assert err < .001
    return [p[0].weight,p[0].bias,w,b], dict(**metrics, fold_max_error=err)


def reuse_direct(p):
    old = ROOT/"models/JEPA-policy.nnue"
    assert old.read_bytes()==SRC.read_bytes()
    source = ROOT/"runs/policy/direct.bin"
    raw = torch.from_numpy(np.fromfile(source,dtype="<f4"))
    pos = 0
    with torch.no_grad():
        for a in p.parameters():
            a.copy_(raw[pos:pos+a.numel()].view_as(a))
            pos += a.numel()
    assert pos == len(raw)
    p.eval().requires_grad_(False)


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    enc = frozen()
    encoder_hash = digest(enc)
    train, valid = data(4,100), data(0,4)
    assert BATCH==4096
    for width in (200,32):
        p = network(width)
        meta = dict(seed=SEED, training_games=48000, validation_games=2000, base=SRC.name, batch=BATCH,
                    encoder_sha256=encoder_hash, latent_horizon=2, hidden=width, epochs=8,
                    temporal_train=len(train[1]), temporal_validation=len(valid[1]),
                    training="Frozen encoder. Predict two-ply displacement by MSE on all in-game starts, freeze, then fit a move decoder by cross-entropy.",
                    decoder_lr_multiplier=10, learning_rates=LR, policy_floats=641*width+128)
        meta["temporal_loss"] = fit(enc,p,(train[0],train[1],None),"temporal")
        meta["predictor_before_decoder_sha256"] = digest(p[:3])
        meta["all_temporal_validation"] = temporal_metrics(enc,p,valid)
        if width==200:
            tr, va = moves(train), moves(valid)
            assert (len(tr[1]),len(va[1])) == (2506378,103040)
        meta.update(train_moves=len(tr[1]),validation_moves=len(va[1]))
        meta["decoder_loss"] = fit(enc,p,tr,"decoder")
        meta["predictor_after_decoder_sha256"] = digest(p[:3])
        assert meta["predictor_before_decoder_sha256"] == meta["predictor_after_decoder_sha256"]
        first, meta["policy"] = fold(enc,p,va)
        d = network(width)
        if width == 32 and (ROOT/"runs/policy/direct.bin").exists():
            reuse_direct(d)
            meta["direct_source"] = "runs/policy/direct.bin"
        else:
            meta["direct_loss"] = fit(enc,d,tr,"direct")
        direct, meta["directpolicy"] = fold(enc,d,va)
        if "direct_source" in meta:
            raw = b"".join(a.cpu().numpy().astype("<f4").tobytes() for a in direct)
            assert (ROOT/"models/JEPA-policy.nnue.policy").read_bytes()[len(raw):] == raw
        assert digest(enc) == encoder_hash
        base = OUT/f"policy{width}.nnue"
        side = Path(str(base)+".policy")
        base.write_bytes(SRC.read_bytes())
        save_bin(side,first+direct)
        assert side.stat().st_size == 2*meta["policy_floats"]*4
        assert not Path(str(base)+".pred").exists()
        meta["sha256"] = {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (base,side)}
        meta["elapsed_s"] = round(time.monotonic()-START,2)
        if DEVICE=="cuda":
            meta["peak_cuda_reserved_mib"] = torch.cuda.max_memory_reserved()/2**20
        base.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
        print("Saved",base,meta["policy"],meta["directpolicy"],flush=True)


if __name__ == "__main__":
    START = time.monotonic()
    main()
