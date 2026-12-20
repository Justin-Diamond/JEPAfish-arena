"""Matched 520 study. Merge the three pawn targets and reuse their two released channels."""
import argparse
import json
import time
from types import SimpleNamespace

import torch
from named10 import (OUT as TEN, Select, labels, EXTRA_SLOTS, SLOTS, Named, KEYS,
                     check, checksum, DEVICE, EPOCHS, SEED, OrderedData, Scaled,
                     dataset, digest, evaluate, fit, save_bin)

RULE = 'clip(0.5 + (2 * passed - isolated - doubled) / 12, 0, 1)'
VARIANTS = ('p','n','q','nq')


class SelectActive(Select):
    """Every active auxiliary label keeps the same loss coefficient as in Named 10."""
    def __init__(self,active):
        super().__init__()
        self.register_buffer('active',torch.tensor(active,dtype=torch.float32).repeat_interleave(2))

    def forward(self,z):
        return super().forward(z)*self.active


@torch.no_grad()
def extra(x,knight,queen):
    a=labels(x)
    score=(.5+(2*a[:,4:6]-a[:,2:4]-a[:,:2])*(8./12.)).clamp(0,1)
    a[:,:4]=0
    a[:,4:6]=score
    if knight or queen:
        from nq_targets import candidates
        for b,v in zip(x.split(4096),a.split(4096)):
            options=candidates(b)
            if knight: v[:,:2]=options[knight]
            if queen: v[:,2:4]=options[queen]
    assert torch.isfinite(a).all() and a.min()>=0 and a.max()<=1
    return a


@torch.no_grad()
def assess(model,train,valid,aux,keys):
    x,y,ids=valid
    current=x[ids]
    truth=torch.cat((y[ids,1:],extra(current,*keys[:2])),1).double()
    baseline=torch.cat((train.y[train.idx,1:].double().mean(0),aux[train.idx].double().mean(0)))
    z=torch.cat([model.encoder(b)[:,SLOTS+EXTRA_SLOTS] for b in current.split(4096)]).double()
    shifts=[]
    cols=SLOTS+EXTRA_SLOTS
    result={}
    for j,key in enumerate(KEYS+keys):
        if not key: continue
        pair=slice(2*j,2*j+2)
        actual=truth[:,pair]
        pred=z[:,pair]
        ref=baseline[pair]
        err=pred-actual
        scale=100 if j not in (0,7,8,9) else {0:40,7:16,8:1,9:2}[j]
        row=dict(indices=cols[pair],scale=scale,mae=float(err.abs().mean()*scale),
                 r2=float(1-err.square().sum()/(ref-actual).square().sum()),
                 zero_pct=float(100*(pred==0).double().mean()),rule_zero_pct=float(100*(actual==0).double().mean()))
        if j in (4,5):
            piece=1 if j==4 else 4
            counts=(current//64==piece).sum(-1)
            one=counts==1
            avg=actual[one].mean()
            row.update(one_piece_n=int(one.sum()),one_piece_mae=float(err[one].abs().mean()*scale),
                       one_piece_r2=float(1-err[one].square().sum()/(avg-actual[one]).square().sum()))
        result[key]=row
    return result


def run(variant,train,valid,choices):
    dest=TEN.with_name('structure-'+variant+'.nnue')
    assert not any(dest.with_suffix(s).exists() for s in ('.nnue','.json','.predictor'))
    control=json.loads(TEN.with_suffix('.json').read_bytes())
    assert control['sha256']==digest(TEN)
    knight=choices.get('knight') if 'n' in variant else None
    queen=choices.get('queen') if 'q' in variant else None
    assert bool(knight)==('n' in variant) and bool(queen)==('q' in variant)
    keys=(knight,queen,'pawn_structure','exposed','bishop_pair','rook_access')
    active=[bool(k) for k in keys]
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision('high')
    m=Scaled(260,False)
    m.head=Named(m.head)
    m.extra=SelectActive(active)
    with torch.no_grad(): m.encoder.bias[250:260].fill_(.5)
    check(m.head)
    z=torch.ones(1,520,requires_grad=True)
    m.extra(z).sum().backward()
    assert z.grad.nonzero()[:,1].tolist()==sorted(i for j,i in enumerate(EXTRA_SLOTS) if active[j//2])
    params=[*m.encoder.parameters(),*m.head.rows(),*m.predictor.parameters()]
    initial=checksum(params)
    assert initial==control['initial_sha256']
    m.to(DEVICE)
    print('Constructing targets',variant,keys,flush=True)
    aux=extra(train.x,knight,queen)
    args=SimpleNamespace(batch=4096,weight=4.,best=False,match_jepa_rng=True,extra_full=True,extra_targets=aux)
    t=time.time()
    fit(m,train,valid,'jepa',args,EPOCHS)
    torch.set_float32_matmul_precision('highest')
    metrics=evaluate(m,valid,True)
    report=assess(m,train,valid,aux,keys)
    save_bin(dest,[*m.encoder.parameters(),*m.head.rows()])
    predictor=dest.with_suffix('.predictor')
    save_bin(predictor,m.predictor.parameters())
    assert dest.stat().st_size==204629*4 and predictor.stat().st_size==67144*4
    meta=dict(variant=variant,training_games=48000,validation_games=2000,training_positions=train.count,
              validation_positions=len(valid[2]),seed=SEED,epochs=EPOCHS,batch=args.batch,
              trainable_evaluator_parameters=200461,evaluator_parameters=204629,training_only_predictor_parameters=67144,
              initial_sha256=initial,sha256=digest(dest),predictor_sha256=digest(predictor),
              metrics=metrics,named_terms=report,device=DEVICE,elapsed_s=round(time.time()-t,2),
              pawn_formula=RULE,active=active,choices=choices,control_sha256=control['sha256'],
              notes='R2 vs per-view train means. Conditional R2 uses pooled validation mean where exactly one own piece of that type exists. New scales 0 to 100. Disabled auxiliary slots receive only standard training.')
    dest.with_suffix('.json').write_text(json.dumps(meta,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print('Ready',dest.name,metrics['mae_pawns']*100,report['pawn_structure'],flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('variants',nargs='+',choices=VARIANTS)
    cli.add_argument('--knight')
    cli.add_argument('--queen')
    args=cli.parse_args()
    data=OrderedData(dataset(4,100))
    valid=dataset(0,4)
    assert (data.count,len(valid[2]))==(2583267,106199)
    for v in args.variants:
        run(v,data,valid,dict(knight=args.knight,queen=args.queen))
