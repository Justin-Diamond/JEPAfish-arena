"""Do current Dozen readings or JEPA forecasts predict new structural and tactical issues?"""
import os
for key in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[key]="2"
from pathlib import Path
import sys
import json
import numpy as np
from scipy.special import expit
from scipy.stats import rankdata
from scipy.optimize import minimize
import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"training"))
from extra_labels import targets,_paths
from horizons import matched
from scale import Scaled,DEVICE,digest,dataset
from single import forecast

NET=ROOT/"models/named/dozen.nnue"
PRED=ROOT/"models/presearch12/shared520.nnue.pred"
OUT=ROOT/"runs/single/future_risk.json"
KEYS=("doubled","exposed")
BINS=("[0,.02)","[.02,.05)","[.05,.10)","[.10,.20)","[.20,+)")


def weights(m,path):
    w=torch.from_numpy(np.fromfile(path,dtype="<f4"))
    cursor=0
    for p in m:
        p.copy_(w[cursor:cursor+p.numel()].view_as(p))
        cursor+=p.numel()
    assert cursor==len(w)


def attacks(rows):
    # Count threatened men and threatened pawns for each color, excluding kings.
    ids=rows[:,0].long()
    sq=ids%64
    occupied=((1<<sq)*(ids<768)).sum(1)
    links=(_paths(ids.device)[ids[:,:,None],sq[:,None,:]] & occupied[:,None,None])==0
    out=[]
    for side in (0,1):
        owner=ids//384==side
        attacked=(links & (~owner)[:,:,None]).any(1)&owner
        piece=ids//64%6
        out.append(torch.stack([(attacked&(piece<5)).sum(1),(attacked&(piece==0)).sum(1)],1))
    return torch.stack(out,1)


def load(net,start,stop):
    x,y,ids=matched(dataset(start,stop))
    seq=ids.cpu().numpy()
    games=np.r_[0,np.cumsum(np.diff(seq)>1)]
    assert games[-1]+1==(stop-start)*500
    a=targets(x)[:,[0,1,6,7]].reshape(-1,2,2)>0
    now=a[ids]
    window=torch.stack([a[ids+h].flip(2) if h%2 else a[ids+h] for h in range(1,7)],0)
    future=window[-1]
    ever=window.any(0)
    readings=[]
    controls=[]
    sanity=[]
    for i in ids.split(4096):
        b=x[i]
        z=net.encoder(b)
        f=forecast(net.predictor,z,0.)
        d=torch.stack((z,f),-1)[:,[250,510,253,513]]
        readings.append(((d-.25)/.12).clamp_min(0).view(-1,2,2,2))
        sanity.append((net.encoder(x[i+6])-f).square().mean(1))
        pawn=(b<64).sum(-1)
        count=(b<320).sum(-1)
        material=y[i,1:3]*40
        state=torch.cat((torch.stack((pawn,count,material),2),attacks(b)),2).float()
        move=state.new_tensor([1.,0.]).view(1,2,1).expand(len(i),-1,-1)
        controls.append(torch.cat((move,state,state.flip(1)),2))
    X=torch.cat(controls).double().cpu().numpy()
    pred=torch.cat(readings).double().cpu().numpy()
    game=np.repeat(games[:,None],2,1)
    data={}
    for j,key in enumerate(KEYS):
        mask=(~now[:,j]).cpu().numpy()
        data[key]=(X[mask],pred[:,j][mask],game[mask],future[:,j].cpu().numpy()[mask],ever[:,j].cpu().numpy()[mask])
    return data,len(seq),float(torch.cat(sanity).double().mean())


def interval(value,ifn,g):
    # Cluster influence for a statistic whose IF entries already include the denominator.
    score=np.bincount(g,weights=ifn)
    se=np.linalg.norm(score)*np.sqrt(2000/1999)
    return [float(value-1.96*se),float(value+1.96*se)]


def auc(y,s):
    # DeLong influence for each side/start observation. Cluster scores by game below.
    p=y.sum()
    n=len(y)-p
    ra=rankdata(s)
    v=(ra[y]-rankdata(s[y]))/n
    u=1-(ra[~y]-rankdata(s[~y]))/p
    assert abs(v.mean()-u.mean())<1e-10
    avg=v.mean()
    influence=np.empty(len(y))
    influence[y]=(v-avg)/p
    influence[~y]=(u-avg)/n
    return float(avg),influence


def calibrate(A,y,B):
    mean=A.mean(0)
    sd=A.std(0).clip(min=1e-6)
    a=np.ascontiguousarray(np.c_[np.ones(len(A)),(A-mean)/sd])
    b=np.c_[np.ones(len(B)),(B-mean)/sd]
    target=y.astype(float)
    def objective(w):
        z=a@w
        reg=w.copy()
        reg[0]=0
        return ((np.logaddexp(0,z)-target*z).sum()+.5*(reg@reg))/len(y),(a.T@(expit(z)-target)+reg)/len(y)
    res=minimize(objective,np.zeros(a.shape[1]),method="L-BFGS-B",jac=True,
                 options={"gtol":1e-7,"ftol":1e-11,"maxiter":120})
    assert res.success,res.message
    return expit(b@res.x)


def nonlinear(summary,train,test,k,controls=None):
    x,p,_,*ys=train
    b,q,g,*outcomes=test
    y=outcomes[k]
    def buckets(v):
        return np.searchsorted([.02,.05,.10,.20],v[:,0],side="right")
    def design(X,v):
        return np.c_[X,np.eye(5)[buckets(v),1:]]
    if controls is None:
        controls=calibrate(x,ys[k],b)
    pred=calibrate(design(x,p),ys[k],design(b,q))
    residual=y.astype(float)-controls
    total=(y-pred)**2
    delta=residual**2-total
    saving=delta.mean()
    ref=summary["brier"]["controls"]
    assert abs(ref-(residual**2).mean())<1e-9
    summary["brier"]["binned"]=float(total.mean())
    summary["brier"]["controls_minus_binned"]=dict(
        saving=float(saving),ci95=interval(saving,(delta-saving)/len(y),g),
        relative_pct=float(100*saving/ref))
    rows={}
    influence=[]
    bucket=buckets(q)
    for j,label in enumerate(BINS):
        m=bucket==j
        value=residual[m].mean()
        ifn=m*(residual-value)/m.sum()
        influence.append((value,ifn))
        rows[label]=dict(expected=float(controls[m].mean()),observed=float(y[m].mean()),
                         residual=float(value),ci95=interval(value,ifn,g))
    diff=influence[2][0]-influence[0][0]
    rows["bin_05_10_minus_00_02"]=dict(delta=float(diff),ci95=interval(diff,influence[2][1]-influence[0][1],g))
    summary["adjusted_bins"]=rows
    print("Adjusted",rows["bin_05_10_minus_00_02"],summary["brier"]["controls_minus_binned"],flush=True)


def describe(train,test,k):
    x,p,_,*ys=train
    b,q,g,*outcomes=test
    y=outcomes[k]
    buckets=np.searchsorted([.02,.05,.10,.20],q[:,0],side="right")
    summary=dict(eligible=len(y),fit_eligible=len(x),events=int(y.sum()),rate=float(y.mean()),bins={})
    rows=[]
    for j,label in enumerate(BINS):
        m=buckets==j
        r=y[m].mean()
        influence=m*(y-r)/m.sum()
        rows.append((r,influence))
        summary["bins"][label]=dict(n=int(m.sum()),events=int(y[m].sum()),games=len(np.unique(g[m])),
                                    rate=float(r),ci95=interval(r,influence,g))
    diff=rows[2][0]-rows[0][0]
    summary["bin_05_10_minus_00_02"]=dict(delta=diff,ci95=interval(diff,rows[2][1]-rows[0][1],g))
    a1,i1=auc(y,q[:,0])
    a2,i2=auc(y,q[:,1])
    summary["auc"]=dict(current=a1,current_ci95=interval(a1,i1,g),forecast=a2,forecast_ci95=interval(a2,i2,g),
                        forecast_minus_current=a2-a1,difference_ci95=interval(a2-a1,i2-i1,g))
    print("Observed",summary,flush=True)
    tests={}
    def append(X,R,indices):
        return np.concatenate([X,R[:,indices]],1)
    for name,ix in (("controls",[]),("current",[0]),("forecast",[1]),("both",[0,1])):
        estimate=calibrate(append(x,p,ix),ys[k],append(b,q,ix))
        tests[name]=(y-estimate)**2
        if name=="controls":
            controls=estimate
    summary["brier"]={key:float(scores.mean()) for key,scores in tests.items()}
    for a,bname in (("controls","current"),("controls","forecast"),("controls","both"),("current","both")):
        d=tests[a]-tests[bname]
        v=d.mean()
        summary["brier"][a+"_minus_"+bname]=dict(saving=float(v),ci95=interval(v,(d-v)/len(d),g),
                                               relative_pct=float(100*v/tests[a].mean()))
    nonlinear(summary,train,test,k,controls)
    return summary


@torch.no_grad()
def main():
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    meta=json.loads((PRED.parent/"training.json").read_bytes())
    assert digest(NET)==meta["files"]["shared520"]["sha256"]
    assert digest(PRED)==meta["files"]["shared520"]["pred_sha256"]
    net=Scaled(260).requires_grad_(False).eval()
    weights([*net.encoder.parameters(),*net.head.parameters()],NET)
    weights(net.predictor.parameters(),PRED)
    net.to(DEVICE)
    test,n,mse=load(net,0,4)
    assert n==98199 and abs(mse-meta["validation"]["6"]["shared"]["latent_mse"])<1e-6
    train,t,_=load(net,4,12)
    result=dict(model_sha256=digest(NET),forecast_sha256=digest(PRED),horizon=6,
                fit_shards=[4,11],fit_games=4000,fit_starts=t,test_shards=[0,3],test_games=2000,test_starts=n,
                latent_mse=mse,
                method="All matched starts permit 8 further plies within game. Evaluate each side if exact current count is zero. "
                       "Outcomes are a positive count on that same side at ply six or at any ply one to six. Odd offsets swap channels. "
                       "Scores decode max(0,(activation-.25)/.12) from current embedding or the frozen six-ply forecast. "
                       "These are count estimates, not probabilities. Rank AUC gives ties half credit. Intervals use game-clustered "
                       "normal influence estimates including paired DeLong for AUC. No multiplicity adjustment. "
                       "Calibrations fit separate logistic regressions on shards 4 to 11 for each outcome with standardized features "
                       "and L2 weight 1 excluding intercept. Controls are side to move, pawn count, nonking count, material, "
                       "attacked nonking count and attacked pawn count for both sides. Brier savings favor the larger model when positive. "
                       "Calibration intervals condition on the fits. No engine retraining. These recorded continuations are not forced lines.",
                results={})
    update="--append-bins" in sys.argv
    if update:
        existing=json.loads(OUT.read_bytes())
        for field in ("fit_starts","test_starts","model_sha256","forecast_sha256"):
            assert result[field]==existing[field]
        result["results"]=existing["results"]
    result["adjusted_method"]=("Adjusted bins give observed minus mean predicted event rates from held-out "
        "controls-only logistic calibration. The binned alternative refits the same controls plus indicators "
        "of the four non-reference current-reading bins. It allows nonmonotonicity and uses no forecast.")
    for key in KEYS:
        if update:
            for k,name in enumerate(("at_six","within_six")):
                print(key,name,flush=True)
                nonlinear(result["results"][key][name],train[key],test[key],k)
            continue
        result["results"][key]={}
        for k,name in enumerate(("at_six","within_six")):
            print(key,name,flush=True)
            row=describe(train[key],test[key],k)
            result["results"][key][name]=row
            print("Brier",row["brier"],flush=True)
    OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
