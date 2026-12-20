"""Compare weight sharing across forecast horizons on a frozen 520 or 384 evaluator."""
from copy import deepcopy
import json
import time
import numpy as np
import torch
from torch import nn
from single import H, forecast, objective, validate
from scale import ROOT, Scaled, DEVICE, digest, save_bin, dataset
from horizons import BATCH, RATES, SEED, matched
from train import batches

OUT=ROOT/"models/presearch"
BASE=ROOT/"models/named/structure-nq.nnue"
WIDTH=520


def compact_train():
    # Stage small shards on the host so the transient mirrored boards and masks
    # are released before copying the complete sample to a shared GPU.
    xs,ys,indices=[],[],[]
    count=0
    for start in range(4,100,4):
        x,y,ids=dataset(start,start+4)
        xs.append(x.cpu())
        ys.append(y.cpu())
        indices.append(ids.cpu()+count)
        count+=len(x)
    return tuple(torch.cat(values).to(DEVICE) for values in (xs,ys,indices))


@torch.no_grad()
def load_base():
    meta=json.loads(BASE.with_suffix(".json").read_bytes())
    assert meta["sha256"]==digest(BASE)
    m=Scaled(WIDTH//2,False)
    raw=torch.from_numpy(np.fromfile(BASE,dtype="<f4"))
    n=0
    for p in [*m.encoder.parameters(),*m.head.parameters()]:
        p.copy_(raw[n:n+p.numel()].view_as(p))
        n+=p.numel()
    assert n==len(raw)==787*(WIDTH//2)+9
    assert meta["training_games"]==48000 and meta["evaluator_parameters"]==n
    return m.to(DEVICE).eval().requires_grad_(False)


def main():
    t=time.monotonic()
    OUT.mkdir(exist_ok=True,parents=True)
    names=(f"shared{WIDTH}",f"three{WIDTH}")
    head_count=129*WIDTH+64
    for stem in names:
        assert all(not (OUT/(stem+suffix)).exists() for suffix in (".nnue",".nnue.pred"))
    assert not (OUT/"training.json").exists()
    model=load_base()
    torch.manual_seed(SEED)
    # Same initial coefficients, labels, starts and schedule in both arms.
    shared=nn.Sequential(nn.Linear(WIDTH,64),nn.ReLU(),nn.Linear(64,WIDTH)).to(DEVICE)
    separate=nn.ModuleList([deepcopy(shared) for _ in H])
    # Fixed signed offsets encode the requested horizon. No learned embeddings.
    pattern=torch.tensor([.125,-.125]*32,device=DEVICE)
    control=[pattern*((h-6)/2) for h in H]
    assert sum(p.numel() for p in shared.parameters())==head_count
    train=matched(compact_train() if WIDTH==384 else dataset(4,100))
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
    for name,module,params in ((names[0],shared,head_count),(names[1],separate,3*head_count)):
        net=OUT/(name+".nnue")
        pred=OUT/(name+".nnue.pred")
        save_bin(net,[*model.encoder.parameters(),*model.head.parameters()])
        save_bin(pred,module.parameters())
        assert digest(net)==digest(BASE) and pred.stat().st_size==4*params
        # Re-read the flat stream in native head order and verify all shapes and offsets.
        assert net.read_bytes()==BASE.read_bytes()
        stream=np.fromfile(pred,dtype="<f4")
        assert np.isfinite(stream).all()
        shapes=[(64,WIDTH),(64,),(WIDTH,64),(WIDTH,)]*(params//head_count)
        cursor=0
        for shape,p in zip(shapes,module.parameters(),strict=True):
            assert tuple(p.shape)==shape
            np.testing.assert_array_equal(stream[cursor:cursor+p.numel()].reshape(shape),p.detach().cpu().numpy())
            cursor+=p.numel()
        assert cursor==params
        files[name]=dict(sha256=digest(net),pred_sha256=digest(pred),predictor_parameters=params,
                         stored_parameters=net.stat().st_size//4+params,bytes=net.stat().st_size+pred.stat().st_size)
    meta=dict(frozen_base=BASE.relative_to(ROOT).as_posix(),training_games=48000,validation_games=2000,
              training_starts=len(train[2]),validation_starts=len(valid[2]),horizons=H,rates=RATES,
              batch=BATCH,seed=SEED,history=history,device=DEVICE,elapsed_s=round(time.monotonic()-t,2),
              signal="Before ReLU add alternating +0.125, -0.125 multiplied by (h-6)/2. No learned control weights.",
              objective=f"Latent MSE over {WIDTH} activations, smooth L1 over the original four concepts in both views and win-probability MSE. Same starts and all horizons in both arms.",
              validation=metrics,files=files)
    if WIDTH==384 and DEVICE=="cuda":
        meta["peak_reserved_bytes"]=torch.cuda.max_memory_reserved()
        print("Peak CUDA MiB",meta["peak_reserved_bytes"]/2**20,flush=True)
    (OUT/"training.json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(files,flush=True)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument("--dozen",action="store_true")
    choice.add_argument("--small",action="store_true")
    args=parser.parse_args()
    if args.small:
        WIDTH=384
        OUT=ROOT/"models/presearch384"
        BASE=ROOT/"models/named/dozen384.nnue"
    if args.dozen:
        OUT=ROOT/"models/presearch12"
        BASE=ROOT/"models/named/dozen.nnue"
    main()
