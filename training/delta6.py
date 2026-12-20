"""Predict changes to four two-sided concept measurements from the current board.

No move, reply, future board or heuristic computation is required at inference.
The frozen evaluator was JEPA trained. This new policy target uses measured
concepts. Only the eight forecast deltas feed the learned move decoder.
"""
import hashlib
import json
from pathlib import Path
import time

import torch
from torch import nn
from torch.nn import functional as F

from first_nnue import ROOT, BATCH, batches, blocks, digest, eligible
from move_policy import frozen, SEED, SRC
from scale_policy import LR, moves
from train import DEVICE, save_bin

OUT = ROOT / "models/scale"
KEYS = ["material", "space", "activity", "king_safety"]


def inputs(start,stop):
    x,ids,concepts = blocks(start,stop,concepts=True)
    valid = eligible(ids,6)
    assert len(valid) == len(ids) - 1000*(stop-start)
    _,ix,m = moves((x,None,valid))
    return x,valid,concepts,ix,m


def predict(enc, net, x, ids):
    with torch.no_grad():
        return torch.cat([net(enc(x[i])) for i in ids.split(BATCH)])


def measure(pred,actual):
    stats={}
    for name,dt in [("zero",-actual),("predicted",pred-actual)]:
        err=dt.double().view(-1,4,2)
        scaled = (err.abs().mean((0,2))*err.new_tensor([40,100,100,100])).tolist()
        stats[name]=dict(mae=dict(zip(KEYS,scaled)),normalized_mae=err.abs().mean().item(),
                         normalized_mse=err.square().mean().item())
    return stats


def score(logits,labels):
    scores=logits.view(-1,2,64)
    return dict(exact_move=(scores.argmax(-1)==labels).all(-1).float().mean().item(),
                cross_entropy=F.cross_entropy(scores.flatten(0,1),labels.flatten()).item())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(h, enc, train, valid):
    start=time.monotonic()
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    x,ids,y,im,m=train
    vx,vi,vy,vm,vl=valid
    # Even horizons preserve the side to move. Both targets refer to the same
    # viewpoint. Use the exact same in-game start indices for two and six plies.
    delta=y[ids+h]-y[ids]
    scale=delta.std(0).clamp_min(.001)
    net=nn.Sequential(nn.Linear(512,32), nn.ReLU(), nn.Linear(32,8)).to(DEVICE)
    opt=torch.optim.AdamW(net.parameters(),lr=LR[0],fused=DEVICE=='cuda')
    ids0=torch.arange(len(ids),device=DEVICE)
    for epoch,lr in enumerate(LR):
        opt.param_groups[0]["lr"]=lr
        for j in batches(ids0,SEED+epoch):
            z=enc(x[ids[j]])
            loss=F.mse_loss(net(z),delta[j]/scale)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        print(h,"delta",epoch+1,round(time.monotonic()-start,1),flush=True)
    net.requires_grad_(False).eval()
    torch.set_float32_matmul_precision("highest")
    # Export actual (normalized board units) changes, not standardized targets.
    net[2].weight.mul_(scale[:,None])
    net[2].bias.mul_(scale)
    signature=digest(net)
    yhat = predict(enc,net,x,im)
    change = predict(enc,net,vx,vi)
    telemetry=measure(change,vy[vi+h]-vy[vi])
    vh=predict(enc,net,vx,vm)
    norm=yhat.std(0).clamp_min(.0001)
    decoder=nn.Linear(8,128).to(DEVICE)
    opt=torch.optim.AdamW(decoder.parameters(),lr=.01,fused=DEVICE=="cuda")
    for epoch,lr in enumerate(LR):
        opt.param_groups[0]["lr"]=lr*5
        for j in batches(torch.arange(len(m),device=DEVICE),SEED+epoch):
            logits=decoder(yhat[j]/norm)
            loss=F.cross_entropy(logits.reshape(-1,64),m[j].flatten())
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
    decoder.requires_grad_(False).eval()
    decoder.weight.div_(norm[None,:])
    assert signature==digest(net)
    metrics = score(decoder(vh),vl)
    final = OUT / f"delta{h}.nnue"
    final.write_bytes(SRC.read_bytes())
    side=Path(str(final)+".policy")
    save_bin(side,[*net.parameters(),*decoder.parameters()])
    assert side.stat().st_size==17832*4
    meta = dict(kind="concept change",seed=SEED,base=SRC.name,hidden=32,horizon=h,
                policy_floats=17832,training_games=48000,validation_games=2000,epochs_each_stage=len(LR),
                forecast_train=len(ids),forecast_valid=len(vi),train_moves=len(m),validation_moves=len(vl),
                training="Fit future minus current measured concepts. Freeze, then train source and destination logits on predicted changes only.",
                feature_order=KEYS,order_within_pair="mover, opponent",units=[40,100,100,100],
                forecast=telemetry,policy=metrics,forecast_sha256=signature,
                sha256={p.name:sha(p) for p in (final,side)},elapsed=round(time.monotonic()-start,1))
    final.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(h,telemetry,metrics,flush=True)
    return [net[0].weight,net[0].bias,decoder.weight @ net[2].weight,
            decoder.weight @ net[2].bias+decoder.bias]


if __name__=="__main__":
    OUT.mkdir(exist_ok=True,parents=True)
    enc=frozen()
    key=digest(enc)
    train,valid=inputs(4,100), inputs(0,4)
    print(DEVICE,"train, valid",len(train[1]),len(valid[1]),flush=True)
    first=run(6,enc,train,valid)
    second=run(2,enc,train,valid)
    assert digest(enc)==key
    model=OUT/"fold6.nnue"
    model.write_bytes(SRC.read_bytes())
    side=Path(str(model)+".policy")
    save_bin(side,first+second)
    assert side.stat().st_size==2*20640*4
    model.with_suffix(".json").write_text(json.dumps(dict(policy="delta6",directpolicy="delta2",
        policy_floats=20640,hidden=32,sha256={p.name:sha(p) for p in (model,side)}),indent=2)+"\n",encoding="utf8")
