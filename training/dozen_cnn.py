"""Spatial JEPA evaluators with 12 fixed concept pairs and a trainable value row."""
import argparse
import json
import time
from types import SimpleNamespace

import torch
from torch import nn

from dozen import (auxiliary, decode, GAIN, NAMES, SCALES, DEVICE, SEED, EPOCHS,
                   OrderedData, dataset, fit, evaluate, save_bin, digest)
from wide import ROOT, Grid, NamedHead, Model

OUT = ROOT / "models/dozen-cnn"
MAGIC = {512:b"JPWIDE01",712:b"JPWIDE03"}


class Aux(nn.Module):
    def forward(self,z):
        # The final eight slots go to the fixed selector rows of the native head.
        return GAIN*z[:,-24:-8]


def build(width):
    torch.manual_seed(SEED)
    m=Model()
    m.encoder=Grid(width)
    m.head=NamedHead(nn.Linear(width,9))
    m.predictor=nn.Sequential(nn.Linear(width,64),nn.ReLU(),nn.Linear(64,width))
    with torch.no_grad():
        m.predictor[-1].weight.mul_(.1)
        m.predictor[-1].bias.zero_()
        m.encoder.projection.bias[-24:].fill_(.5)
    m.extra=Aux()
    z=torch.linspace(0,1,width).reshape(1,-1).requires_grad_()
    torch.testing.assert_close(m.extra(z),z[:,-24:-8]*GAIN)
    torch.testing.assert_close(m.head(z)[:,1:],z[:,-8:])
    (m.extra(z).sum()+m.head(z)[:,1:].sum()).backward()
    assert z.grad.nonzero()[:,1].tolist()==list(range(width-24,width))
    return m.to(DEVICE)


@torch.no_grad()
def concepts(m,valid,baseline,width):
    x,y,ids=valid
    aux,counts=auxiliary(x[ids])
    truth=decode(torch.cat((y[ids,1:],aux),1).double(),counts)
    slots=list(range(width-8,width))+list(range(width-24,width-8))
    z=torch.cat([m.encoder(x[i])[:,slots] for i in ids.split(4096)]).double()
    pred=decode(z)
    result={}
    for j,name in enumerate(NAMES):
        loc=slice(2*j,2*j+2)
        actual=truth[:,loc]
        estimate=pred[:,loc]
        err=estimate-actual
        ref=baseline[loc]-actual
        r2=float(1-err.square().sum()/ref.square().sum())
        row=dict(indices=slots[loc],scale=SCALES[j],offset=.25 if j in (6,9) else 0.,
                 mae=float(err.abs().mean()),r2=r2,r2_vs_training_mean=r2,
                 training_mean=baseline[loc].tolist(),baseline_mae=float(ref.abs().mean()),
                 zero_pct=float((estimate==0).double().mean()*100),
                 rule_zero_pct=float((actual==0).double().mean()*100),
                 activation_zero_pct=float((z[:,loc]==0).double().mean()*100),
                 cp_per_activation=(100*m.head.weight[0,slots[loc]].double()).tolist())
        if j in (6,9):
            detected=estimate>=.5
            positive=actual>0
            row.update(positive_n=int(positive.sum()),above_target_cap=int((actual>6.25).sum()),
                       positive_mae=float(err[positive].abs().mean()),
                       recall_at_half=float(detected[positive].double().mean()),
                       precision_at_half=float(positive[detected].double().mean()) if detected.any() else None,
                       false_positive_rate=float(detected[~positive].double().mean()))
        result[name]=row
    return result


def run(width,train,valid,args,baseline):
    path=OUT/f"cnn{width}.jpc"
    assert not any(path.with_suffix(ext).exists() for ext in (".jpc",".predictor",".json"))
    torch.set_float32_matmul_precision("high")
    torch.backends.cudnn.allow_tf32=True
    m=build(width)
    print("Start",width,DEVICE,flush=True)
    start=time.monotonic()
    fit(m,train,valid,"jepa",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32=False
    metrics=evaluate(m,valid,True)
    terms=concepts(m,valid,baseline,width)
    for i,k in enumerate(("material_mae","space_mae","activity_mae","safety_mae")):
        assert abs(terms[NAMES[i]]["mae"]-metrics[k])<.001
    encoder=sum(p.numel() for p in m.encoder.parameters())
    learned=encoder+width+1
    stored=learned+8*(width+1)
    predictive=sum(p.numel() for p in m.predictor.parameters())
    assert sum(p.numel() for p in m.parameters())==learned+predictive
    arrays=[*m.encoder.parameters(), *m.head.exported()]
    assert all(torch.isfinite(p).all() for p in arrays)
    raw=MAGIC[width]+b"".join(p.detach().cpu().numpy().astype("<f4").tobytes() for p in arrays)
    assert len(raw)==stored*4+8==805932+(width-512)*362*4
    path.write_bytes(raw)
    predictor=path.with_suffix(".predictor")
    save_bin(predictor,m.predictor.parameters())
    assert predictor.stat().st_size==4*predictive
    meta=dict(kind=path.stem,seed=SEED,training_games=48000,validation_games=2000,
              training_positions=train.count,validation_positions=len(valid[2]),
              epochs=EPOCHS,batch=args.batch,horizon=4,mask_fraction=.12,temporal_weight=args.weight,
              device=DEVICE,latent_width=width,encoder_parameters=encoder,
              evaluator_parameters=stored,trainable_evaluator_parameters=learned,
              stored_evaluator_floats=stored,bytes=len(raw),training_only_predictor_parameters=predictive,
              trainable_total=learned+predictive,explicit_per_side=12,general_joint=width-24,
              sha256=digest(path),predictor_sha256=digest(predictor),metrics=metrics,named_terms=terms,
              elapsed_s=round(time.monotonic()-start,2),mode="blended",
              architecture="Mover-relative 12x8x8 planes. Conv3x3 16 channels, conv3x3 stride 2 with 86 channels, conv1x1 with 22 channels. ReLU after each. Flatten 352, project to latent width and clip to [0,1]. One value readout, 24 concept slots, 8 fixed reporting rows. Separate 64-hidden residual JEPA predictor is training-only.",
              targets="Same dozen labels, gain, offsets, schedule and 4-ply EMA as training/dozen.py. For doubled and exposed, decode max(0,(z-.25)/.12). All 12 are trained as paired channels, native UCI shows the first four.")
    path.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Ready",path.name,metrics["mae_pawns"]*100,learned,stored,predictive,meta["elapsed_s"],flush=True)


def main(widths):
    torch.set_num_threads(2)
    OUT.mkdir(exist_ok=True,parents=True)
    train=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert (train.count,len(valid[2]))==(2583267,106199)
    print("Computing the 12 concept labels",flush=True)
    aux,counts=auxiliary(train.x)
    mean=torch.cat((train.y[train.idx,1:].mean(0,dtype=torch.float64),aux[train.idx].mean(0,dtype=torch.float64)))
    baseline=decode(mean[None],counts[train.idx].mean(0,dtype=torch.float64)[None])[0]
    del counts
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True,extra_full=True,extra_targets=aux.mul_(GAIN))
    for width in widths:
        run(width,train,valid,args,baseline)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("widths",nargs="+",type=int,choices=tuple(MAGIC))
    main(cli.parse_args().widths)
