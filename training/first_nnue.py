"""Train a JEPA-only NNUE representation, then fit fixed-encoder concept predictions.

Run from root. Stage 1 deliberately reads only piece-square lists and boundaries.
Stage 2 never reads engine evaluations, results or the previous model weights.
"""
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import math
import time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from train import Encoder, Model, DEVICE, save_bin

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/first"
WEIGHTS = ROOT / "models/JEPA-first.nnue"
SEED, BATCH, EPOCHS, TIED = 724, 4096, 6, 32
NAMES = ("Material", "Space", "Activity", "King safety")
HORIZONS = (4,6,8)
COEFFS = (40.,1.,2.,1.)


def blocks(start,stop,concepts=False):
    xx, yy, ii = [], [], []
    offset=0
    for k in range(start,stop):
        with np.load(ROOT/f"data/shard{k:03}.npz") as d:
            x, idx = d["x"],d["valid"]
            if concepts:
                labels = d["y"][:,1:9].reshape(-1,4,2).copy()
        # Shards begin each game after six plies and omit its last four
        # indices from valid starts. Orientation requires no evaluation label.
        starts=np.r_[0,idx[1:][np.diff(idx)>1]]
        assert len(starts)==500 and len(x)==len(idx)+4*len(starts)
        black=(np.arange(len(x))-np.repeat(starts,np.diff(np.r_[starts,len(x)])))%2==1
        other=np.where(x==768,768,((x+384)%768)^56)
        views=np.stack([x,other],1)
        views[black]=views[black,::-1]
        xx.append(views)
        ii.append(idx+offset)
        if concepts:
            labels[black]=labels[black,:,::-1]
            yy.append(labels.reshape(-1,8))
        offset+=len(x)
    tensor=lambda rows: torch.from_numpy(np.concatenate(rows)).to(DEVICE)
    return tensor(xx),tensor(ii).long(),tensor(yy) if concepts else None


def eligible(ids,h):
    if h==4:
        return ids
    gap=h-4
    return ids[:-gap][ids[gap:]==ids[:-gap]+gap]


def batches(ids,seed):
    rng=torch.Generator(device=DEVICE).manual_seed(seed)
    return ids[torch.randperm(len(ids),generator=rng,device=DEVICE)].split(BATCH)


def tie(net):
    # A learned piece-type subspace, invariant to location. No piece values
    # are supplied. Copy the tied rows into the ordinary NNUE file at export.
    rows=net.feature.view(12,64,256)[:,:,:TIED]
    rows.copy_(rows.mean(dim=1,keepdim=True).expand_as(rows))


def digest(net):
    return hashlib.sha256(b''.join(p.detach().cpu().numpy().astype('<f4').tobytes()
                                   for p in net.parameters())).hexdigest()


def pretrain():
    start=time.monotonic()
    torch.manual_seed(SEED)
    x,ids,_=blocks(4,100)
    m=Model().to(DEVICE)
    m.head.requires_grad_(False)
    with torch.no_grad():
        tie(m.encoder)
        m.encoder.bias[:TIED].fill_(.35)
    target=deepcopy(m.encoder).requires_grad_(False)
    opt=torch.optim.AdamW([{'params':m.encoder.parameters()},{'params':m.predictor.parameters()}],
                          lr=.002,weight_decay=.01,fused=DEVICE=='cuda')
    stats=dict(seed=SEED, games=48000,positions=len(ids),epochs=EPOCHS,batch=BATCH,
               tied=TIED,encoder_labels=[],mask=.12,ema_step=.025,history=[])
    print(stats,flush=True)
    for epoch in range(EPOCHS):
        total=torch.zeros(2,device=DEVICE)
        for n,i in enumerate(batches(ids,SEED+epoch)):
            progress=(epoch+n*BATCH/len(ids))/EPOCHS
            lr=.00008+.0012*(1+math.cos(math.pi*progress))/2
            opt.param_groups[0]["lr"]=lr
            opt.param_groups[1]["lr"]=lr*2
            z=m.encoder(x[i])
            with torch.no_grad():
                later=target(x[i+4])
            pred=m.forecast(z.masked_fill(torch.rand_like(z)<.12,0))
            temporal=F.mse_loss(pred,later)
            variance=F.relu(.095-torch.sqrt(z.var(0,unbiased=False)+1.e-5)).mean()
            loss=temporal+.5*variance
            opt.zero_grad(set_to_none=True)
            loss.backward()
            # Aggregate square gradients before Adam so the tied parameters
            # really train as one embedding for each color and piece type.
            with torch.no_grad():
                g=m.encoder.feature.grad.view(12,64,256)[:,:,:TIED]
                g.copy_(g.mean(1,keepdim=True).expand_as(g))
            opt.step()
            with torch.no_grad():
                for t,p in zip(target.parameters(),m.encoder.parameters()):
                    t.lerp_(p,.025)
                total+=len(i)*torch.stack([temporal,variance])
        stats['history'].append((total/len(ids)).tolist())
        print('JEPA',epoch+1,stats['history'][-1],round(time.monotonic()-start,2),flush=True)
    stats['encoder_sha256']=digest(m.encoder)
    torch.save(m.encoder.state_dict(),RUN/'encoder.pt')
    (RUN/'encoder.json').write_text(json.dumps(stats,indent=2)+'\n',encoding='utf8')


@torch.no_grad()
def fit_concepts(m,x,ids,y):
    # Solve all eight named linear probes at once. An intercept is allowed
    # for each side's concept. There is no independent value target or bias.
    gram=torch.zeros((513,513),device=DEVICE,dtype=torch.float64)
    rhs=torch.zeros((513,8),device=DEVICE,dtype=torch.float64)
    torch.set_float32_matmul_precision('highest')
    for i in ids.split(BATCH):
        z=m.encoder(x[i])
        a=torch.cat([z,torch.ones_like(z[:,:1])],1)
        gram+=(a.T@a).double()
        rhs+=(a.T@y[i]).double()
    reg=torch.eye(513,device=DEVICE,dtype=torch.float64)*.5
    reg[-1,-1]=0
    w=torch.linalg.solve(gram+reg,rhs).T.float()
    m.head.weight[1:].copy_(w[:,:512])
    m.head.bias[1:].copy_(w[:,512])
    for p in (m.head.weight,m.head.bias):
        p[0].zero_()
        for k,c in enumerate(COEFFS):
            p[0].add_((p[2*k+1]-p[2*k+2])*c)
    torch.set_float32_matmul_precision('high')


def fit_horizon(m,x,ids,y,h):
    # Only the residual predictor trains here. All horizons share one
    # immutable encoder and the exact same named concept readouts.
    torch.manual_seed(SEED+1)
    m.predictor=Model().predictor.to(DEVICE)
    opt=torch.optim.AdamW(m.predictor.parameters(),lr=.001,fused=DEVICE=='cuda')
    weights=torch.tensor([3,3,1,1,1,1,1,1],device=DEVICE)
    for epoch,lr in enumerate((.0007,.0005,.00025,.0001)):
        opt.param_groups[0]['lr']=lr
        for i in batches(ids,SEED+epoch):
            z=m.encoder(x[i])
            p=m.forecast(z)
            latent=F.mse_loss(p,m.encoder(x[i+h]))
            d=m.head(p)[:,1:]-y[i+h]
            label=(F.smooth_l1_loss(d,torch.zeros_like(d),beta=.04,reduction='none')*weights).mean()
            loss=latent+.10*label
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
    m.predictor.eval()


@torch.no_grad()
def evaluate(m,valid,h):
    x,starts,y=valid
    ids=eligible(starts,h)
    errors=[]
    for i in ids.split(BATCH):
        z=m.encoder(x[i])
        p=m.forecast(z)
        t=m.encoder(x[i+h])
        now=m.head(z)[:,1:]
        later=m.head(p)[:,1:]
        parts=[(a-b).abs().reshape(-1,4,2).mean(2) for a,b in
               [(now,y[i]),(now,y[i+h]),(later,y[i+h])]]
        parts.extend(((s-t).square().mean(1,keepdim=True) for s in (z,p)))
        errors.append(torch.cat(parts,1))
    err=torch.cat(errors).double().mean(0).cpu()
    def scores(i):
        return dict(zip(NAMES,(err[i:i+4]*torch.tensor([40,100,100,100])).tolist()))
    return dict(positions=len(ids),current=scores(0),persistence=scores(4),forecast=scores(8),
                persistence_latent_mse=err[12].item(),forecast_latent_mse=err[13].item())


def train_heads():
    torch.manual_seed(SEED)
    meta=json.loads((RUN/'encoder.json').read_bytes())
    m=Model().to(DEVICE)
    m.encoder.load_state_dict(torch.load(RUN/'encoder.pt',map_location=DEVICE,weights_only=True))
    m.eval().requires_grad_(False)
    assert digest(m.encoder)==meta['encoder_sha256']
    x,ids,y=blocks(4,100,True)
    valid=blocks(0,4,True)
    fit_concepts(m,x,ids,y)
    meta.update(concepts=NAMES,coefficients=COEFFS,scalar_labels=False,validation_games=2000,
                independent_value_head=False,encoder_frozen=True,horizons={},ridge=.5,
                stored_floats=201481+3*66112, current_readout_sha256=digest(m.head))
    print('Concepts ready',flush=True)
    predictors=[]
    for h in HORIZONS:
        use=eligible(ids,h)
        fit_horizon(m,x,use,y,h)
        assert digest(m.encoder)==meta['encoder_sha256']
        assert digest(m.head)==meta['current_readout_sha256']
        meta['horizons'][h]=dict(train=len(use),**evaluate(m,valid,h))
        print(h,meta['horizons'][h],flush=True)
        predictors.extend(m.predictor.parameters())
    save_bin(WEIGHTS,[*m.encoder.parameters(),*m.head.parameters()])
    sidecar=Path(str(WEIGHTS)+'.pred')
    save_bin(sidecar,predictors)
    assert WEIGHTS.stat().st_size==201481*4 and sidecar.stat().st_size==66112*3*4
    meta['sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (WEIGHTS,sidecar)}
    WEIGHTS.with_suffix('.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    print('Saved',WEIGHTS,flush=True)


if __name__=="__main__":
    RUN.mkdir(parents=True,exist_ok=True)
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['all','encoder','heads'],default='all')
    stage=parser.parse_args().stage
    if stage!='heads':
        pretrain()
    if stage!='encoder':
        train_heads()
