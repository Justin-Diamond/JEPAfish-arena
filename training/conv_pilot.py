"""Frozen JEPA representation vs direct value training on the same 48k games.

Run from the repository root. All deployed evaluations are full-board convolutions.
The only input metadata used by the encoder is the side to move.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import time

import torch
from torch import nn
import torch.nn.functional as F
from train import DEVICE, dataset

OUT = Path("models/conv-pilot")
BATCH = 2048
SEED = 724
PRETRAIN = 4
EPOCHS = 6


def encoder():
    return nn.Sequential(nn.Conv2d(12,32,3,padding=1,bias=False), nn.BatchNorm2d(32), nn.ReLU(),
                         nn.Conv2d(32,16,1,bias=False), nn.BatchNorm2d(16), nn.ReLU()
                         ).to(DEVICE, memory_format=torch.channels_last)


def board(x):
    # Piece-square indices use the mover's perspective. Drop the padding slot.
    a = torch.zeros((len(x),769), device=x.device)
    a.scatter_(1,x[:,0].long(),1.)
    return a[:,:768].view(-1,12,8,8).contiguous(memory_format=torch.channels_last)


def batches(ids, epoch):
    gen = torch.Generator(device=DEVICE).manual_seed(SEED+epoch)
    return ids[torch.randperm(len(ids), generator=gen, device=DEVICE)].split(BATCH)


def pretrain(model,x,ids):
    # No evaluation, game result, material, or concept labels enter this stage.
    target = deepcopy(model).requires_grad_(False)
    predictor = nn.Sequential(nn.Conv2d(16,32,3,padding=1,bias=False),nn.BatchNorm2d(32),
                              nn.ReLU(),nn.Conv2d(32,16,1)).to(DEVICE,memory_format=torch.channels_last)
    opt = torch.optim.AdamW(list(model.parameters())+list(predictor.parameters()),lr=.002)
    for epoch in range(PRETRAIN):
        total = torch.zeros((),device=DEVICE)
        opt.param_groups[0]["lr"] = .002 * .65**epoch
        for i in batches(ids,epoch):
            # Both networks use batch statistics. The target sees unmasked future boards.
            goal = target(board(x[i+4]))
            z = model(board(x[i]))
            mask = torch.rand((len(i),1,8,8),device=DEVICE)<.125
            prediction = predictor(z.masked_fill(mask,0))
            loss = F.mse_loss(prediction,goal)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            with torch.no_grad():
                for t,p in zip(target.parameters(),model.parameters()):
                    t.lerp_(p,.02)
                total += loss.detach()*len(i)
        print("Predictive epoch",epoch+1,"loss",round(total.item()/len(ids),6),flush=True)
    model.eval().requires_grad_(False)
    return predictor.eval()


@torch.no_grad()
def save(name,model,head):
    # Fold batch normalizations into the convolution weights for inference.
    arrays = []
    for k in (0,3):
        conv,bn = model[k:k+2]
        scale = bn.weight/torch.sqrt(bn.running_var+bn.eps)
        arrays.extend([conv.weight*scale[:,None,None,None],bn.bias-bn.running_mean*scale])
    arrays += [head.weight,head.bias]
    buf = b'JPCONV01'+b''.join(a.cpu().numpy().astype('<f4').tobytes() for a in arrays)
    assert len(buf)==8+5041*4
    dest = OUT/(name+'.jpc')
    dest.write_bytes(buf)
    return hashlib.sha256(buf).hexdigest()


def fit(name,model,data,valid,frozen):
    torch.manual_seed(SEED+1)
    head = nn.Linear(1024,1).to(DEVICE)
    x,y,ids = data
    vx,vy,vi = valid
    groups = [dict(params=head.parameters(),lr=.006)]
    if not frozen:
        groups.append(dict(params=model.parameters(),lr=.002))
    opt = torch.optim.AdamW(groups)
    before = deepcopy(model.state_dict())
    history=[]
    for epoch in range(EPOCHS):
        model.train(not frozen)
        scale = .08+.92*.5*(1+math.cos(math.pi*epoch/(EPOCHS-1)))
        for group,base in zip(opt.param_groups,(.006,.002)):
            group['lr']=base*scale
        for i in batches(ids,epoch):
            v = head(model(board(x[i])).flatten(1)).flatten()
            truth=y[i,0]
            loss = F.smooth_l1_loss(v,truth,beta=1.5)+6*F.mse_loss((v/2).sigmoid(),(truth/2).sigmoid())
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            pred=torch.cat([head(model(board(vx[i])).flatten(1)).flatten() for i in vi.split(BATCH)])
            mae=(vy[vi,0]-pred).abs().mean().item()
            print(name,epoch+1,"MAE",round(mae,4),flush=True)
            history.append(mae)
    if frozen:
        assert all(torch.equal(before[k],v) for k,v in model.state_dict().items())
    return dict(sha256=save(name,model,head),validation_mae_pawns=history,
                frozen=frozen, fitted_parameters=1025 if frozen else 5041)


def main():
    began=time.monotonic()
    OUT.mkdir(parents=True,exist_ok=True)
    torch.manual_seed(SEED)
    data=dataset(4,100)
    valid=dataset(0,4)
    x,_,idx=data
    stats=dict(training_games=48000,training_positions=len(idx),validation_games=2000,
               validation_positions=len(valid[2]),seed=SEED,pretrain_epochs=PRETRAIN,
               value_epochs=EPOCHS, batch=BATCH,params=5041,horizon=4,device=DEVICE)
    print(stats,flush=True)
    initial=encoder()
    model=deepcopy(initial)
    predictor=pretrain(model,x,idx)
    with torch.no_grad():
        vx,_,vi=valid
        errs=[]
        for i in vi.split(BATCH):
            now=model(board(vx[i]))
            later=model(board(vx[i+4]))
            errs.append(torch.stack([F.mse_loss(now,later),F.mse_loss(predictor(now),later)])*len(i))
        stats['persistence_mse'],stats['prediction_mse']=(torch.stack(errs).sum(0)/len(vi)).tolist()
    for name,net,frozen in [('frozen',model,True),('direct',deepcopy(initial),False),
                            ('random',initial.eval().requires_grad_(False),True)]:
        stats[name]=fit(name,net,data,valid,frozen)
        stats["elapsed_s"]=round(time.monotonic()-began,2)
        (OUT/'metrics.json').write_text(json.dumps(stats,indent=2)+'\n',encoding='utf8')
        print("Saved",name,"at",stats["elapsed_s"],flush=True)


if __name__=='__main__':
    main()
