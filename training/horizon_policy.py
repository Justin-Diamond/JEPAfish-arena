"""Fit and freeze two future-embedding predictors, then decode their changes for move ordering."""
import json
from pathlib import Path
import time
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from first_nnue import blocks, eligible, batches, digest as module_hash, BATCH
from train import DEVICE, save_bin
from horizon_encoder import SOURCE, OUT, make, ROOT, digest
from scale_policy import LR, moves

SEED=2400
H=(6,7)


@torch.no_grad()
def restore():
    model=make().eval().requires_grad_(False)
    assert digest(SOURCE)==json.loads(SOURCE.with_suffix(".json").read_bytes())["sha256"]
    raw=torch.from_numpy(np.fromfile(SOURCE,dtype="<f4"))
    offset=0
    for p in [*model.encoder.parameters(),*model.head.parameters()]:
        p.copy_(raw[offset:offset+p.numel()].view_as(p))
        offset+=p.numel()
    assert offset==len(raw)
    return model.encoder


@torch.no_grad()
def prepare(enc,start,end,quantize):
    x,ids,_=blocks(start,end)
    ii=eligible(ids,7)
    assert len(ii)==len(ids)-3*(end-start)*500
    _,pos,y=moves((x,None,ii))
    # After 7 plies the side to move has flipped. Keep the ORIGINAL
    # perspective for both future targets including the square coordinates.
    def cache(swap):
        out=[]
        for board in x.split(BATCH):
            z=enc(board.flip(1) if swap else board)
            out.append((z*255).round().byte().cpu() if quantize else z)
        return torch.cat(out)
    to=lambda a:a.cpu() if quantize else a
    return cache(False),cache(True),to(ii),to(pos),to(y)


def network():
    torch.manual_seed(SEED)
    p=nn.Sequential(nn.Linear(712,64),nn.ReLU(),nn.Linear(64,712),nn.Linear(712,128)).to(DEVICE)
    with torch.no_grad():
        p[2].weight.mul_(.1)
        p[2].bias.zero_()
    return p


def train(heads,data,temporal):
    optim=[]
    for p in heads:
        p.requires_grad_(False)
        mod=p[:3] if temporal else p[3]
        mod.requires_grad_(True)
        optim.append(torch.optim.AdamW(mod.parameters(),lr=LR[0],fused=DEVICE=="cuda"))
    hist=[]
    for epoch,lr in enumerate(LR):
        for opt in optim:
            opt.param_groups[0]["lr"]=lr*(1 if temporal else 10)
        losses=torch.zeros(2,device=DEVICE)
        n=0
        for j in np.random.default_rng(SEED+epoch).permutation(len(data)):
            a,b,t,i,y=data[j]
            ids=(t if temporal else i).to(DEVICE)
            a=a.to(DEVICE)
            if temporal:
                b=b.to(DEVICE)
            else:
                y=y.to(DEVICE)
            n+=len(ids)
            for rows in batches(torch.arange(len(ids),device=DEVICE),SEED+epoch+int(j)*100):
                pos=ids[rows]
                z=a[pos].float()/255
                for k,(p,opt,h) in enumerate(zip(heads,optim,H)):
                    if temporal:
                        goal=(b if h==7 else a)[pos+h].float()/255
                        loss=F.mse_loss(z+p[:3](z),goal)
                    else:
                        loss=F.cross_entropy(p(z).view(-1,64),y[rows].flatten())
                    opt.zero_grad(set_to_none=True)
                    loss.backward()
                    opt.step()
                    losses[k]+=len(rows)*loss.detach()
            del a,b,y
        hist.append((losses/n).tolist())
        print("forecast" if temporal else "move",epoch+1,hist[-1],round(time.monotonic()-START,2),flush=True)
    for p in heads:
        p.requires_grad_(False).eval()
    return hist


@torch.no_grad()
def export(enc,heads,meta):
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32=False
    a,b,t,i,y=prepare(enc,0,4,False)
    meta.update(valid_starts=len(t),valid_moves=len(i))
    z=a[i]
    folded=[]
    scores=[]
    for h,p in zip(H,heads):
        delta=(b if h==7 else a)[t+h]-a[t]
        pred=p[:3](a[t])
        w=p[3].weight@p[2].weight
        bias=p[3].weight@p[2].bias+p[3].bias
        logits=p(z)
        err=(F.linear(p[:2](z),w,bias)-logits).abs().max().item()
        assert err<.001
        folded.extend([p[0].weight,p[0].bias,w,bias])
        scores.append(logits)
        native=OUT/f"predictor{h}.bin"
        save_bin(native,p.parameters())
        meta[str(h)]=dict(copy_mse=delta.square().mean().item(),
                          forecast_mse=(delta-pred).square().mean().item(),
                          fold_max_error=err,sha256=digest(native))
    for h,logits in zip(("6","7","6.5"),[*scores,(scores[0]+scores[1])/2]):
        meta.setdefault(h,{}).update(
            both_top1=(logits.view(-1,2,64).argmax(2)==y).all(1).float().mean().item(),
            cross_entropy=F.cross_entropy(logits.view(-1,64),y.flatten()).item())
    base=OUT/"cnn712.nnue"
    base.write_bytes((ROOT/"models/scale/medium-free.nnue").read_bytes())
    side=Path(str(base)+".policy")
    raw=b"JPHORIZ1"+SOURCE.read_bytes()+b"".join(v.cpu().numpy().astype("<f4").tobytes() for v in folded)
    assert len(raw)==1527148 and all(torch.isfinite(v).all() for v in folded)
    temp=side.with_suffix(".tmp")
    temp.write_bytes(raw)
    temp.replace(side)
    meta.update(sha256={p.name:digest(p) for p in (side,base,SOURCE)},elapsed_s=time.monotonic()-START)
    base.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n")
    print("Exported",meta,flush=True)


if __name__=="__main__":
    START=time.monotonic()
    encoder=restore()
    torch.set_float32_matmul_precision("high")
    trainsets=[]
    for start in range(4,100,12):
        trainsets.append(prepare(encoder,start,start+12,True))
        print("Cached",start+12,round(time.monotonic()-START,2),flush=True)
    heads=[network(),network()]
    meta=dict(seed=SEED,training_games=48000,validation_games=2000,training_starts=sum(len(s[2]) for s in trainsets),
              training_moves=sum(len(s[3]) for s in trainsets),training_cache="8-bit rounded CNN activations. FP32 validation and deployment.",
              horizons=H,policy="Equal mean of 6 and 7 ply logits. Separate frozen predictors of future latent change and linear move decoders.",
              epochs_per_stage=len(LR),training_horizon_control="Both use 7-ply-valid starts and the original player perspective.")
    meta["forecast_loss"]=train(heads,trainsets,True)
    hashes=[module_hash(p[:3]) for p in heads]
    meta["decoder_loss"]=train(heads,trainsets,False)
    assert hashes==[module_hash(p[:3]) for p in heads]
    meta["frozen_predictor_hashes"]=hashes
    del trainsets
    export(encoder,heads,meta)
