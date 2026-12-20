"""Named 520 with separate pawn terms, knight centrality and queen mobility."""
import json
import time
from types import SimpleNamespace

import torch
from torch import nn
from named10 import (OUT as TEN, EXTRA, SLOTS, KEYS, Named, labels, check, checksum,
                     DEVICE, EPOCHS, SEED, OrderedData, Scaled, dataset, digest, evaluate, fit, save_bin)
from nq_targets import RULES, candidates

OUT=TEN.with_name("dozen.nnue")
NAMES=KEYS+("knight_center","queen_mobility")+EXTRA
SCALES=(40,100,100,100,6,27,1/.12,8,8,1/.12,1,2)
INDICES=SLOTS+[260*v+i for i in range(248,256) for v in (0,1)]
# train.fit applies 12 * mean squared error. Equal scale on predictions and targets
# changes this to 16 * mean squared error without touching the shared trainer.
GAIN=(16/12)**.5


class Aux(nn.Module):
    def forward(self,z):
        return GAIN*z.view(-1,2,260)[:,:,248:256].transpose(1,2).reshape(-1,16)


@torch.no_grad()
def auxiliary(x):
    a=labels(x)
    result=torch.empty((len(x),16),device=x.device)
    result[:,4:]=a
    for b,y in zip(x.split(4096),result.split(4096)):
        terms=candidates(b)
        y[:,:2]=terms["knight_center"]
        y[:,2:4]=terms["queen_mobility"]
    # Retain exact counts separately, including any above the trainable cap.
    counts=torch.cat((a[:,:2]*8,a[:,6:8]*16),1)
    result[:,4:6]=(.25+.12*counts[:,:2]).clamp_max(1)
    result[:,10:12]=(.25+.12*counts[:,2:]).clamp_max(1)
    assert torch.isfinite(result).all() and result.min()>=0 and result.max()<=1
    return result,counts


def decode(z,counts=None):
    out=z.clone()
    for j,scale in enumerate(SCALES):
        ix=slice(j*2,j*2+2)
        if j in (6,9):
            dest=0 if j==6 else 2
            out[:,ix]=((z[:,ix]-.25)*scale).clamp_min(0) if counts is None else counts[:,dest:dest+2]
        else:
            out[:,ix]*=scale
    return out


@torch.no_grad()
def assess(m,valid,baseline,indices=INDICES):
    x,y,ids=valid
    a,counts=auxiliary(x[ids])
    truth=decode(torch.cat((y[ids,1:],a),1).double(),counts)
    z=torch.cat([m.encoder(x[b])[:,indices] for b in ids.split(4096)]).double()
    pred=decode(z)
    terms={}
    for j,name in enumerate(NAMES):
        idx=slice(2*j,2*j+2)
        actual=truth[:,idx]
        estimated=pred[:,idx]
        err=estimated-actual
        ref=baseline[idx]-actual
        r2=float(1-err.square().sum()/ref.square().sum())
        row=dict(indices=indices[idx],scale=SCALES[j],offset=.25 if j in (6,9) else 0.,
                 mae=float(err.abs().mean()),r2=r2,r2_vs_training_mean=r2,
                 baseline_mae=float(ref.abs().mean()),training_mean=baseline[idx].tolist(),
                 zero_pct=float((estimated==0).double().mean()*100),
                 rule_zero_pct=float((actual==0).double().mean()*100),
                 activation_zero_pct=float((z[:,idx]==0).double().mean()*100),
                 cp_per_activation=(100*m.head.weight[0,indices[idx]].double()).tolist())
        if j in (6,9):
            positive=actual>0
            detected=estimated>=.5
            row.update(positive_n=int(positive.sum()),above_target_cap=int((actual>6.25).sum()),
                       positive_mae=float(err[positive].abs().mean()),
                       recall_at_half=float(detected[positive].double().mean()),
                       precision_at_half=float(positive[detected].double().mean()) if detected.any() else None,
                       false_positive_rate=float(detected[~positive].double().mean()))
        terms[name]=row
    return terms


def main():
    assert not any(OUT.with_suffix(ext).exists() for ext in (".nnue",".json",".predictor"))
    control=json.loads(TEN.with_suffix(".json").read_bytes())
    assert digest(TEN)==control["sha256"]
    torch.set_num_threads(2)
    train=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert (train.count,len(valid[2]))==(2583267,106199)
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    m=Scaled(260,False)
    m.head=Named(m.head)
    m.extra=Aux()
    with torch.no_grad():
        m.encoder.bias[250:260].fill_(.5)
        params=lambda:[*m.encoder.parameters(),*m.head.rows(),*m.predictor.parameters()]
        assert checksum(params())==control["initial_sha256"]
        m.encoder.bias[248:250].fill_(.5)
    initial=checksum(params())
    check(m.head)
    z=torch.linspace(0,1,520).reshape(1,-1).requires_grad_()
    torch.testing.assert_close(m.extra(z),z[:,INDICES[8:]]*GAIN)
    m.extra(z).sum().backward()
    assert z.grad.nonzero()[:,1].tolist()==sorted(INDICES[8:])
    m.to(DEVICE)
    print("Preparing twelve targets",DEVICE,flush=True)
    aux,counts=auxiliary(train.x)
    mean=torch.cat((train.y[train.idx,1:].mean(0,dtype=torch.float64),aux[train.idx].mean(0,dtype=torch.float64)))
    baseline=decode(mean[None],counts[train.idx].mean(0,dtype=torch.float64)[None])[0]
    del counts
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True,extra_full=True,extra_targets=aux.mul_(GAIN))
    t=time.time()
    print("Training",initial,flush=True)
    fit(m,train,valid,"jepa",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    metrics=evaluate(m,valid,True)
    terms=assess(m,valid,baseline)
    save_bin(OUT,[*m.encoder.parameters(),*m.head.rows()])
    predictor=OUT.with_suffix(".predictor")
    save_bin(predictor,m.predictor.parameters())
    assert OUT.stat().st_size==204629*4 and predictor.stat().st_size==67144*4
    meta=dict(kind="dozen",training_games=48000,validation_games=2000,training_positions=train.count,
              validation_positions=len(valid[2]),seed=SEED,batch=args.batch,epochs=EPOCHS,
              width_per_side=260,general_joint_per_side=248,explicit_per_side=12,unlabeled_per_side=0,
              evaluator_parameters=204629,trainable_evaluator_parameters=200461,
              training_only_predictor_parameters=67144,horizon=4,mask_fraction=.12,temporal_weight=4.,
              initial_sha256=initial,sha256=digest(OUT),predictor_sha256=digest(predictor),
              metrics=metrics,named_terms=terms,device=DEVICE,elapsed_s=round(time.time()-t,2),
              definitions=dict(control["definitions"],knight_center=RULES["knight_center"],queen_mobility=RULES["queen_mobility"]),
              notes="For each pair use max(0,(z-offset)*scale). Doubled and exposed training targets are 0.25 + 0.12 * count capped at 1. Validation uses original counts. Other labels retain existing caps including 6 for knight centrality and 27 for queen mobility. R2 compares against per-view training means. MAE is in native units. Auxiliary loss is 16 times MSE over 16 channels.",
              control_sha256=control["sha256"])
    OUT.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Ready",OUT,metrics["mae_pawns"]*100,{k:v["r2"] for k,v in terms.items()},flush=True)


if __name__=="__main__":
    main()
