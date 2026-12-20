"""Width-only variants of the 520 activation, 12 concept evaluator."""
import argparse
import json
import time
from types import SimpleNamespace

import torch
from torch import nn
from torch.nn import functional as F
from dozen import (OUT, GAIN, DEVICE, EPOCHS, SEED, OrderedData, Scaled, assess, auxiliary,
                   checksum, dataset, decode, digest, evaluate, fit, save_bin)


def slots(width):
    return [width*v+i for d in (4,12) for i in range(width-d,width if d==4 else width-4) for v in (0,1)]


class Named(nn.Module):
    def __init__(self,source,width):
        super().__init__()
        self.weight=nn.Parameter(source.weight[:1].detach().clone())
        self.bias=nn.Parameter(source.bias[:1].detach().clone())
        selectors=torch.zeros(8,width*2)
        selectors[torch.arange(8),slots(width)[:8]]=1.
        self.register_buffer("selectors",selectors)
        self.register_buffer("offsets",torch.zeros(8))

    def rows(self):
        return torch.cat((self.weight,self.selectors)),torch.cat((self.bias,self.offsets))

    def forward(self,z):
        return F.linear(z,*self.rows())


class Aux(nn.Module):
    def forward(self,z):
        return GAIN*z.view(len(z),2,-1)[:,:,-12:-4].transpose(1,2).reshape(-1,16)


def make(width):
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    m=Scaled(width,False)
    m.head=Named(m.head,width)
    m.extra=Aux()
    with torch.no_grad():
        m.encoder.bias[-12:].fill_(.5)
    z=torch.linspace(0,1,2*width).reshape(1,-1).requires_grad_()
    assert torch.equal(m.head(z)[:,1:],z[:,slots(width)[:8]])
    torch.testing.assert_close(m.extra(z),z[:,slots(width)[8:]]*GAIN)
    m.head(z)[0,0].backward()
    assert torch.equal(z.grad,m.head.weight.detach()) and z.grad.count_nonzero()==width*2
    m.zero_grad()
    initial=checksum([*m.encoder.parameters(),*m.head.rows(),*m.predictor.parameters()])
    return m,initial


def run(size,train,valid,args,baseline,control):
    width=size//2
    dest=OUT.with_name(f"dozen{size}.nnue")
    assert not any(dest.with_suffix(ext).exists() for ext in (".nnue",".json",".predictor"))
    m,initial=make(width)
    m.to(DEVICE)
    start=time.time()
    print("Training",size,initial,flush=True)
    fit(m,train,valid,"jepa",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    metrics=evaluate(m,valid,True)
    terms=assess(m,valid,baseline,slots(width))
    save_bin(dest,[*m.encoder.parameters(),*m.head.rows()])
    predictor=dest.with_suffix(".predictor")
    save_bin(predictor,m.predictor.parameters())
    learned=769*width+size+1
    stored=learned+8*(size+1)
    temporal=64*(2*size+1)+size
    assert dest.stat().st_size==stored*4 and predictor.stat().st_size==temporal*4
    meta=dict(control,kind=dest.stem,width_per_side=width,general_joint_per_side=width-12,
              evaluator_parameters=stored,trainable_evaluator_parameters=learned,
              training_only_predictor_parameters=temporal,initial_sha256=initial,sha256=digest(dest),
              predictor_sha256=digest(predictor),metrics=metrics,named_terms=terms,device=DEVICE,
              elapsed_s=round(time.time()-start,2),control_sha256=control["sha256"])
    dest.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Ready",dest.name,metrics["mae_pawns"]*100,{k:v["r2"] for k,v in terms.items()},flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("sizes",type=int,nargs="*",default=[712,384])
    opts=cli.parse_args()
    assert set(opts.sizes)<={384,712}
    torch.set_num_threads(2)
    control=json.loads(OUT.with_suffix(".json").read_bytes())
    assert digest(OUT)==control["sha256"] and make(260)[1]==control["initial_sha256"]
    assert slots(260)==[i for r in control["named_terms"].values() for i in r["indices"]]
    train=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert (train.count,len(valid[2]))==(2583267,106199)
    print("Preparing twelve targets",DEVICE,flush=True)
    aux,counts=auxiliary(train.x)
    mean=torch.cat((train.y[train.idx,1:].mean(0,dtype=torch.float64),aux[train.idx].mean(0,dtype=torch.float64)))
    baseline=decode(mean[None],counts[train.idx].mean(0,dtype=torch.float64)[None])[0]
    del counts
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True,extra_full=True,extra_targets=aux.mul_(GAIN))
    for size in opts.sizes:
        run(size,train,valid,args,baseline,control)
