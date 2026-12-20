"""Replace six general channels per view in Named 520 with explicit targets."""
import json
import time
from types import SimpleNamespace

import torch
from torch import nn
from extra_labels import targets
from named520 import Named, SLOTS, KEYS, check, checksum, OUT as CONTROL
from scale import (DEVICE, EPOCHS, SEED, OrderedData, Scaled, dataset, digest, evaluate, fit, save_bin)

OUT = CONTROL.with_name("named10.nnue")
EXTRA = ("doubled", "isolated", "passed", "exposed", "bishop_pair", "rook_access")
EXTRA_SLOTS = [view*260+i for i in range(250,256) for view in (0,1)]
SCALES = [40,100,100,100,8,8,8,16,1,2]


class Select(nn.Module):
    def forward(self, z):
        return z.view(-1,2,260)[:,:,250:256].transpose(1,2).reshape(-1,12)


@torch.no_grad()
def labels(x):
    result = torch.empty((len(x),12), device=x.device)
    result[:,:8] = targets(x)
    for b,y in zip(x.split(8192), result.split(8192)):
        y[:,8:10] = ((b>=128)&(b<192)).sum(2)>=2
        files = (b%8).long()
        pawns = torch.zeros(len(b),2,8,device=x.device)
        pawns.scatter_add_(2, files, (b<64).float())
        openness = (pawns==0).float()*(1-.5*(pawns.flip(1)>0).float())
        rooks = (b>=192)&(b<256)
        y[:,10:12] = ((openness.gather(2,files)*rooks).sum(2)/2).clamp_max(1)
    assert torch.isfinite(result).all() and result.min()>=0 and result.max()<=1
    return result


@torch.no_grad()
def assess(m, train, valid, extra):
    x,y,ids=valid
    truth=torch.cat((y[ids,1:],labels(x[ids])),1).double()
    indices=SLOTS+EXTRA_SLOTS
    preds=torch.cat([m.encoder(x[b])[:,indices] for b in ids.split(4096)]).double()
    train_mean=torch.cat((train.y[train.idx,1:].mean(0),extra[train.idx].mean(0))).double()
    terms={}
    for j,key in enumerate(KEYS+EXTRA):
        loc=slice(j*2,j*2+2)
        scale=SCALES[j]
        error=(preds[:,loc]-truth[:,loc])*scale
        ref=(train_mean[loc]-truth[:,loc])*scale
        terms[key]=dict(indices=indices[loc],scale=scale,mae=error.abs().mean().item(),
                        mae_by_side=error.abs().mean(0).tolist(),
                        training_mean=(train_mean[loc]*scale).tolist(),
                        baseline_mae=ref.abs().mean().item(),baseline_mae_by_side=ref.abs().mean(0).tolist(),
                        r2_vs_training_mean=(1-error.square().sum()/ref.square().sum()).item(),
                        cp_per_activation=(100*m.head.weight[0,indices[loc]].double()).tolist())
    return terms


def main():
    assert not any(OUT.with_suffix(ext).exists() for ext in (".nnue",".predictor",".json"))
    control=json.loads(CONTROL.with_suffix(".json").read_bytes())
    assert control["sha256"]==digest(CONTROL)
    train=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert (train.count,len(valid[2]))==(2583267,106199)
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    m=Scaled(260,False)
    m.head=Named(m.head)
    m.extra=Select()
    with torch.no_grad():
        m.encoder.bias[256:260].fill_(.5)
    check(m.head)
    z=torch.linspace(0,1,520).reshape(1,-1).requires_grad_()
    assert torch.equal(m.extra(z),z[:,EXTRA_SLOTS])
    m.extra(z).sum().backward()
    assert z.grad.nonzero()[:,1].tolist()==sorted(EXTRA_SLOTS)
    params=[*m.encoder.parameters(),*m.head.rows(),*m.predictor.parameters()]
    assert checksum(params)==control["initial_sha256"]
    with torch.no_grad():
        m.encoder.bias[250:256].fill_(.5)
    initial=checksum(params)
    print("Matched control initialization. Building labels", DEVICE, flush=True)
    m.to(DEVICE)
    extra=labels(train.x)
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True,extra_full=True,extra_targets=extra)
    start=time.time()
    print("Training",DEVICE,initial,flush=True)
    fit(m,train,valid,"jepa",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    metrics=evaluate(m,valid,True)
    terms=assess(m,train,valid,extra)
    save_bin(OUT,[*m.encoder.parameters(),*m.head.rows()])
    predictor=OUT.with_suffix(".predictor")
    save_bin(predictor,m.predictor.parameters())
    assert OUT.stat().st_size==204629*4 and predictor.stat().st_size==67144*4
    info=dict(kind="named10",training_games=48000,validation_games=2000,training_positions=train.count,
              validation_positions=len(valid[2]),seed=SEED,batch=args.batch,epochs=EPOCHS,
              width_per_side=260,evaluator_parameters=204629,trainable_evaluator_parameters=200461,
              unlabeled_per_side=0,mask_fraction=.12,temporal_weight=4.,horizon=4,
              training_only_predictor_parameters=67144,initial_sha256=initial,
              sha256=digest(OUT),predictor_sha256=digest(predictor),metrics=metrics,
              device=DEVICE,elapsed_s=round(time.time()-start,2),named_terms=terms,
              intervention="Six additional named slots per view at indices 250 through 255. Their biases start at 0.5. Add 12 times the mean squared error of the 12 normalized outputs. Original eight selector rows unchanged.",
              value_units="Mover, then opponent. Multiply activations by scale to get native units. First four in pawns or 0–100 points, pawn and exposed counts in pieces, bishop pair binary, rook access 0–2. MAE and baseline MAE in native units. R² pools both sides against training means. Value weights in neural cp per unit activation.",
              definitions=dict(doubled="Excess pawns per file",isolated="Pawns with no friendly pawn on adjacent files",
                               passed="No enemy pawn ahead on this or adjacent files",exposed="Attacked and undefended non-king pieces",
                               bishop_pair="At least two bishops",rook_access="Sum over rooks. 1 on open file, 0.5 if enemy pawns only, 0 otherwise. Capped at 2."),
              value_bias_cp=m.head.bias.item()*100,control="named520",control_sha256=control["sha256"],
              control_initial_sha256=control["initial_sha256"],control_metrics=control["metrics"],
              metrics_minus_control={k:v-control["metrics"][k] for k,v in metrics.items()})
    OUT.with_suffix(".json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Exported",OUT.name,metrics,flush=True)


if __name__=="__main__":
    main()
