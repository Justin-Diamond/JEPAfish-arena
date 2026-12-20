"""Reproduce the 520 structure-nq targets on 712, with two value gradient routes."""
import argparse
import json
import time
from types import SimpleNamespace

import torch
from torch import nn
from torch.nn import functional as F
from scale_named import (OUT, Named, SLOTS, checksum, DEVICE, EPOCHS, SEED,
                         OrderedData, Scaled, dataset, digest, evaluate, fit, save_bin)
from structure_sweep import RULE, extra, assess

EXTRA=[j*356+i for i in range(246,252) for j in (0,1)]
KEYS=("knight_center","queen_mobility","pawn_structure","exposed","bishop_pair","rook_access")
CONTROL=OUT.with_name("structure-nq.nnue")


class Joint(Named):
    def forward(self,z):
        return F.linear(z,*self.rows())


class Aux(nn.Module):
    def forward(self,z):
        return z.reshape(-1,2,356)[:,:,246:252].transpose(1,2).reshape(-1,12)


def check(model,detach):
    z=torch.linspace(.1,.9,712).reshape(1,-1).requires_grad_()
    value=model.head(z)
    assert torch.equal(value[:,1:],z[:,SLOTS])
    assert torch.equal(model.extra(z),z[:,EXTRA])
    value[0,0].backward()
    assert z.grad.view(2,356)[:,:256].count_nonzero()==512
    assert z.grad.view(2,356)[:,256:].count_nonzero()==(0 if detach else 200)
    assert torch.equal(model.head.weight.grad,z)
    model.zero_grad()
    z.grad=None
    (model.head(z)[:,1:].sum()+model.extra(z).sum()).backward()
    assert z.grad.nonzero()[:,1].tolist()==sorted(SLOTS+EXTRA)
    z.grad=None
    model.forecast(z).sum().backward()
    assert z.grad.view(2,356)[:,256:].count_nonzero()==200
    model.zero_grad()


def run(variant,train,valid,aux,control):
    dest=OUT.with_name(variant+".nnue")
    assert not any(dest.with_suffix(s).exists() for s in (".nnue",".predictor",".json"))
    detach=variant=="predictive712"
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    m=Scaled(356,detach)
    m.head=Named(m.head) if detach else Joint(m.head)
    m.extra=Aux()
    with torch.no_grad():
        m.encoder.bias[252:256].fill_(.5)
        params=lambda:[*m.encoder.parameters(),*m.head.rows(),*m.predictor.parameters()]
        assert checksum(params())==json.loads(OUT.with_suffix(".json").read_bytes())["initial_sha256"]
        m.encoder.bias[246:252].fill_(.5)
    initial=checksum(params())
    check(m,detach)
    m.to(DEVICE)
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True,extra_full=True,extra_targets=aux)
    t=time.time()
    print("Training",variant,initial,flush=True)
    fit(m,train,valid,"jepa",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    metrics=evaluate(m,valid,True)
    # Place slots 246:256 at 250:260 per view to reuse the original fidelity calculations.
    def aligned(x):
        return F.pad(m.encoder(x).view(-1,2,356)[:,:,:256],(4,0)).flatten(1)
    terms=assess(SimpleNamespace(encoder=aligned),train,valid,aux,KEYS)
    for key,term in terms.items():
        term["indices"]=[i//260*356+i%260-4 for i in term["indices"]]
        term["cp_per_activation"]=(m.head.weight[0,term["indices"]].double()*100).tolist()
    assert [i for term in terms.values() for i in term["indices"]]==SLOTS+EXTRA
    save_bin(dest,[*m.encoder.parameters(),*m.head.rows()])
    predictor=dest.with_suffix(".predictor")
    save_bin(predictor,m.predictor.parameters())
    assert dest.stat().st_size==280181*4 and predictor.stat().st_size==91912*4
    report=dict(variant=variant,training_games=48000,validation_games=2000,training_positions=train.count,
                validation_positions=len(valid[2]),seed=SEED,epochs=EPOCHS,batch=args.batch,
                width_per_side=356,trainable_evaluator_parameters=280181-8*713,evaluator_parameters=280181,
                unlabeled_per_side=100 if detach else 0,predictive_only_per_side=100 if detach else 0,
                general_joint_per_side=246 if detach else 346,explicit_per_side=10,
                detached=detach,mask_fraction=.12,temporal_weight=args.weight,horizon=4,
                training_only_predictor_parameters=91912,initial_sha256=initial,sha256=digest(dest),
                predictor_sha256=digest(predictor),metrics=metrics,named_terms=terms,device=DEVICE,
                elapsed_s=round(time.time()-t,2),pawn_formula=RULE,active=[True]*6,
                choices=control["choices"],control_sha256=control["sha256"],
                notes="All channels feed the value readout. When detached, the final 100 per view receive only predictive and variance gradients. The structure-nq target scales and R2 conventions are unchanged.")
    dest.with_suffix(".json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Ready",dest.name,metrics["mae_pawns"]*100,{k:v["r2"] for k,v in terms.items()},flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("variants",nargs="*",default=["structure712","predictive712"])
    args=cli.parse_args()
    assert set(args.variants)<={"structure712","predictive712"}
    torch.set_num_threads(2)
    control=json.loads(CONTROL.with_suffix(".json").read_bytes())
    assert control["sha256"]==digest(CONTROL)
    assert control["choices"]==dict(knight=KEYS[0],queen=KEYS[1])
    train=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert (train.count,len(valid[2]))==(2583267,106199)
    print("Preparing targets",DEVICE,flush=True)
    aux=extra(train.x,*KEYS[:2])
    for variant in args.variants:
        run(variant,train,valid,aux,control)
