"""Compare weight sharing across forecast horizons on a frozen named 712 evaluator."""
from copy import deepcopy
import json
import time
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from scale import ROOT, Scaled, DEVICE, digest, save_bin, dataset
from horizons import BATCH, RATES, SEED, matched
from train import batches

OUT=ROOT/"models/single"
BASE=ROOT/"models/named/named712.nnue"
H=(4,6,8)


@torch.no_grad()
def load_base():
    meta=json.loads(BASE.with_suffix(".json").read_bytes())
    assert meta["sha256"]==digest(BASE)
    m=Scaled(356,False)
    raw=torch.from_numpy(np.fromfile(BASE,dtype="<f4"))
    n=0
    for p in [*m.encoder.parameters(),*m.head.parameters()]:
        p.copy_(raw[n:n+p.numel()].view_as(p))
        n+=p.numel()
    assert n==len(raw)==280181
    return m.to(DEVICE).eval().requires_grad_(False)


def forecast(p,z,signal):
    return (z+p[2](F.relu(p[0](z)+signal))).clamp(0,1)


def objective(model,pred,goal,y):
    out=model.head(pred)
    latent=F.mse_loss(pred,goal)
    concept=F.smooth_l1_loss(out[:,1:],y[:,1:],beta=.04)
    value=F.mse_loss(torch.sigmoid(out[:,0]/2),torch.sigmoid(y[:,0]/2))
    return latent+concept+value


@torch.no_grad()
def validate(model,shared,separate,control,data):
    x,y,ids=data
    stats={}
    for j,h in enumerate(H):
        sums={}
        for i in ids.split(BATCH):
            z=model.encoder(x[i])
            goal=model.encoder(x[i+h])
            target=y[i+h]
            variants={"copy":z,"shared":forecast(shared,z,control[j]),
                      "fixed_6_input":forecast(shared,z,0.),"separate":forecast(separate[j],z,0.)}
            for key,v in variants.items():
                scores=model.head(v)
                mse=(goal-v).square().mean(1)
                value=(scores[:,0]-target[:,0]).abs()*100
                concepts=(scores[:,1:]-target[:,1:]).abs().view(len(i),4,2).mean(2)
                out=torch.cat([mse[:,None],value[:,None],concepts],1).double().sum(0)
                sums[key]=sums.get(key,0)+out
            response=variants["shared"]-variants["fixed_6_input"]
            sums["response"]=sums.get("response",0)+response.abs().mean(1).double().sum()
        stats[h]={"mean_abs_latent_response_vs_6":float(sums.pop("response")/len(ids))}
        for k,v in sums.items():
            a,b,c,d,e,f=(v/len(ids)).tolist()
            stats[h][k]=dict(latent_mse=a,value_mae_cp=b,material_mae_pawns=c*40,space_mae=d*100,
                             activity_mae=e*100,safety_mae=f*100)
        if h==6: assert stats[h]["shared"]==stats[h]["fixed_6_input"]
        else: assert stats[h]["mean_abs_latent_response_vs_6"]>0
    return stats


def main():
    t=time.monotonic()
    OUT.mkdir(exist_ok=True,parents=True)
    model=load_base()
    torch.manual_seed(SEED)
    # Same initial coefficients, labels, starts and schedule in both arms.
    shared=nn.Sequential(nn.Linear(712,64),nn.ReLU(),nn.Linear(64,712)).to(DEVICE)
    separate=nn.ModuleList([deepcopy(shared) for _ in H])
    # Fixed signed offsets encode the requested horizon. No learned embeddings.
    pattern=torch.tensor([.125,-.125]*32,device=DEVICE)
    control=[pattern*((h-6)/2) for h in H]
    assert sum(p.numel() for p in shared.parameters())==91912
    train=matched(dataset(4,100))
    valid=matched(dataset(0,4))
    assert (len(train[2]),len(valid[2]))==(2391267,98199)
    print("Training",DEVICE,"shared and independent heads",flush=True)
    opt=torch.optim.AdamW([*shared.parameters(),*separate.parameters()],lr=RATES[0],fused=DEVICE=="cuda")
    history=[]
    for epoch,lr in enumerate(RATES,1):
        opt.param_groups[0]["lr"]=lr
        total=torch.zeros(2,device=DEVICE)
        for x,y,i in batches(train,epoch,BATCH):
            z=model.encoder(x[i])
            opt.zero_grad(set_to_none=True)
            loss=[0.,0.]
            for j,h in enumerate(H):
                future=i+h
                goal=model.encoder(x[future])
                target=y[future]
                loss[0]=loss[0]+objective(model,forecast(shared,z,control[j]),goal,target)/3
                loss[1]=loss[1]+objective(model,forecast(separate[j],z,0.),goal,target)
            (loss[0]+loss[1]).backward()
            opt.step()
            total+=len(i)*torch.stack([loss[0].detach(),loss[1].detach()/3])
        history.append((total/len(train[2])).tolist())
        print(epoch,history[-1],round(time.monotonic()-t,1),flush=True)
    torch.set_float32_matmul_precision("highest")
    metrics=validate(model,shared,separate,control,valid)
    files={}
    for name,module,params in (("named712",shared,91912),("three712",separate,275736)):
        net=OUT/(name+".nnue")
        pred=OUT/(name+".nnue.pred")
        save_bin(net,[*model.encoder.parameters(),*model.head.parameters()])
        save_bin(pred,module.parameters())
        assert digest(net)==digest(BASE) and pred.stat().st_size==4*params
        files[name]=dict(sha256=digest(net),pred_sha256=digest(pred),predictor_parameters=params,
                         stored_parameters=280181+params,bytes=net.stat().st_size+pred.stat().st_size)
    meta=dict(frozen_base=BASE.relative_to(ROOT).as_posix(),training_games=48000,validation_games=2000,
              training_starts=len(train[2]),validation_starts=len(valid[2]),horizons=H,rates=RATES,
              batch=BATCH,seed=SEED,history=history,device=DEVICE,elapsed_s=round(time.monotonic()-t,2),
              signal="Before ReLU add alternating +0.125, -0.125 multiplied by (h-6)/2. No learned control weights.",
              objective="Latent MSE, concept smooth L1 and win-probability MSE. Same starts and all horizons in both arms.",
              validation=metrics,files=files)
    (OUT/"training.json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(files,flush=True)


if __name__=="__main__":
    main()
