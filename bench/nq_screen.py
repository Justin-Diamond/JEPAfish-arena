"""Compare exact knight and queen rules inside the training set only."""
from pathlib import Path
import json
import sys
import torch
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"training"))
from named10 import labels,dataset
from nq_targets import candidates, RULES, SCALES, verify


def rows(start,end):
    x,y,ids=dataset(start,end)
    x,y=x[ids],y[ids]
    ext=labels(x)
    doubled,isolated,passed,exposed,pair,rook=ext.split(2,dim=1)
    merged=(.5+(2*passed-isolated-doubled)*8/12).clamp(0,1)
    n=((64<=x)&(x<128)).sum(2)
    q=((256<=x)&(x<320)).sum(2)
    state=torch.cat([torch.ones_like(y[:,:1]),y[:,1:],merged,exposed,pair,rook,n,q,*candidates(x).values(),y[:,:1]],1)
    return state.double().cpu().numpy()


def main():
    checks=verify()
    train=rows(4,20)
    valid=rows(20,24)
    assert train.shape[1]==22+2*len(RULES)
    gram=train.T@train
    def mse(keys):
        take=list(range(21))+[21+2*i+j for i,k in enumerate(RULES) if k in keys for j in (0,1)]
        coef=np.linalg.solve(gram[np.ix_(take,take)],gram[take,-1])
        return float(((valid[:,take]@coef-valid[:,-1])**2).mean())
    base=mse(())
    def fit(*keys):
        m=mse(keys)
        return dict(mse=m,mse_reduction_pct=100*(1-m/base),rmse_saved_cp=100*(base**.5-m**.5))
    gains={k:fit(k) for k in RULES}
    best=[min((k for k in RULES if k.startswith(t)),key=lambda k:gains[k]["mse"]) for t in ("knight","queen")]
    result=dict(method="OLS with intercept, separate mover/opponent features for material, space, activity, king safety, merged pawn score, exposed pieces, bishop pair, rook file access, and counts of knights and queens. One additional pair per candidate. Mover score clipped to +/-14 pawns. Selection on training shards only. Reported savings are descriptive and subject to selection, not an estimate of match strength.",
                merged="clip(0.5 + (2*passed - isolated - doubled)/12,0,1), using raw counts",
                fit_shards=[4,19],probe_shards=[20,23],fit_positions=len(train),probe_positions=len(valid),
                rules=RULES,caps=SCALES,verified_positions=checks,base_mse=base,extra=gains,best=best,joint=fit(*best))
    path=ROOT/"runs/single/nq_screen.json"
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for k,v in gains.items(): print(k,v)
    print(len(train),len(valid),base,best,result["joint"])


if __name__=="__main__":
    main()
