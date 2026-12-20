"""Offline linear recovery of piece placements from a frozen 520-wide encoder."""
from pathlib import Path
import hashlib
import json
import os

for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[name]="2"

import numpy as np
import torch

ROOT=Path(__file__).resolve().parents[1]
MODEL=ROOT/"models/named/structure-nq.nnue"
OUT=ROOT/"runs/single/board_probe.json"
DEVICE="cuda" if torch.cuda.is_available() else "cpu"
SEED=6743
ALPHA=10.


def mirror(x):
    return np.where(x==768,768,((x+384)%768)^56).astype(np.int16)


def sample(start,stop,count,rng,seen):
    pieces=[]
    for shard in range(start,stop):
        with np.load(ROOT/f"data/shard{shard:03}.npz") as d:
            ids=d["valid"]
            x=d["x"][ids].astype(np.int16)
            black=d["y"][ids,9].astype(bool)
            x[black]=mirror(x[black])
            pieces.append(x)
    x=np.concatenate(pieces)
    x.sort(axis=1)
    reverse=np.sort(mirror(x),axis=1)
    # Deduplicate across turns and the equivalent mirrored color reversal.
    selected=[]
    keys=set()
    for i in rng.permutation(len(x)):
        key=min(x[i].tobytes(),reverse[i].tobytes())
        if key not in seen and key not in keys:
            keys.add(key)
            selected.append(i)
            if len(selected)==count:
                break
    assert len(selected)==count and not keys.intersection(seen)
    return x[selected],keys


def features(x,table,bias):
    y=torch.zeros((len(x),769),device=DEVICE)
    y.scatter_(1,torch.from_numpy(x).to(DEVICE).long(),1.)
    y=y[:,:768]
    other=torch.from_numpy(mirror(np.arange(768))).long().to(DEVICE)
    z=torch.cat([y@table+bias, y@table[other]+bias],1).clamp_(0,1)
    assert torch.equal(y.sum(1).long().cpu(),torch.from_numpy((x<768).sum(1)))
    return z,y


def score(pred,truth):
    k=truth.sum(1).long()
    ix=pred.topk(32,dim=1).indices
    mask=torch.arange(32,device=DEVICE)[None,:]<k[:,None]
    hits=truth.gather(1,ix).bool() & mask
    correct=hits.sum(1)
    actual=int(k.sum())
    complete=int((correct==k).sum())
    return dict(pieces=actual,correct=int(correct.sum()),precision_recall_pct=100*int(correct.sum())/actual,
                mean_board_recall_pct=100*float((correct.double()/k).mean()),
                full_boards=complete,full_board_pct=100*complete/len(k),
                mean_pieces_missed=float((k-correct).double().mean()))


@torch.no_grad()
def main():
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision("highest")
    meta=json.loads(MODEL.with_suffix(".json").read_bytes())
    assert hashlib.sha256(MODEL.read_bytes()).hexdigest()==meta["sha256"]
    w=torch.from_numpy(np.fromfile(MODEL,dtype="<f4")).to(DEVICE)
    table=w[:768*260].view(768,260)
    bias=w[768*260:769*260]
    named=sorted(i for col in meta["named_terms"].values() for i in col["indices"])
    general=sorted(set(range(520))-set(named))
    assert general==list(range(250))+list(range(260,510)) and len(named)==20
    rng=np.random.default_rng(SEED)
    train,seen=sample(4,9,100000,rng,set())
    valid,test=sample(0,4,20000,rng,seen)
    assert not seen.intersection(test)
    z,y=features(train,table,bias)
    x,truth=features(valid,table,bias)
    # Verify the equivalent sparse sum for a sample of the orientations.
    for j,group in enumerate((valid[:64],mirror(valid[:64]))):
        ids=torch.from_numpy(group).to(DEVICE).long()
        sparse=torch.cat((table,torch.zeros_like(table[:1])))[ids].sum(1)
        torch.testing.assert_close((sparse+bias).clamp(0,1),x[:64,j*260:(j+1)*260],rtol=1e-5,atol=2e-6)
    prior=y.mean(0)
    result={"training_frequency":score(prior[None,:].expand(len(x),-1),truth)}
    mean=z.mean(0)
    std=z.std(0,correction=0).clamp_min(1e-6)
    z.sub_(mean).div_(std)
    x.sub_(mean).div_(std)
    gram=z.T@z
    cross=z.T@(y-prior)
    gram.diagonal().add_(ALPHA)
    def decoder(keep):
        a=gram[keep][:,keep].double().cpu()
        b=cross[keep].double().cpu()
        weight=torch.linalg.solve(a,b).float().to(DEVICE)
        return score(x[:,keep]@weight+prior,truth)
    for tag,keep in [("named20",named),("general500",general),("all520",list(range(520)))]:
        result[tag]=decoder(keep)
    small=[]
    for _ in range(5):
        ids=rng.choice(250,size=10,replace=False)
        small.append(decoder(np.r_[ids,ids+260].tolist())["precision_recall_pct"])
    order=np.random.default_rng(SEED).permutation(250)
    curve={}
    for width in (32,64,128,192,250):
        ids=np.sort(order[:width])
        curve[str(width)]=decoder(np.r_[ids,ids+260].tolist())
    assert curve["250"]==result["general500"]
    report=dict(sha256=meta["sha256"],device=DEVICE,alpha=ALPHA,seed=SEED,
                decoder_train=dict(shards=[4,8],positions=len(train)),
                decoder_eval=dict(shards=[0,3],positions=len(valid)),
                canonical_overlap=len(seen.intersection(test)),
                method="Frozen Structure NQ activations. Ridge regression with intercept on standardized activations. "
                       "Rank 768 piece type, relative color and square triples. Supply the true piece count k to every "
                       "method, including the training-frequency prior. The top k hits divided by total piece count "
                       "give pooled precision and recall. Full placement requires every triple to be correct. "
                       "Training and evaluation decoder samples deduplicated by unordered piece placement ignoring "
                       "turn and identifying color swaps reflected along ranks. Engine weights unchanged.",
                caveat="Mover-relative board placement only. No absolute turn, castling rights, en passant or clock "
                       "reconstruction. No chess constraints applied. Decodability is not a count of dedicated neurons, "
                       "evidence that the evaluation uses every decoded fact, or evidence of playing strength. "
                       "The probe is offline. Decoder disjointness applies to the two sampled sets.",
                results=result,random_20_general_paired_pct=small,
                nested_method="First n of a single seeded permutation of 250 general channels, used in both views. "
                              "Fit each decoder independently. Keys count channels per view. This measures linear "
                              "recovery from subsets of a single frozen encoder, not the capacity of smaller engines.",
                nested_permutation=order.tolist(),nested_general_per_view=curve,
                mean_random_20_general_paired_pct=float(np.mean(small)))
    OUT.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(result,small)
    print({k:(v["precision_recall_pct"],v["full_board_pct"]) for k,v in curve.items()})


if __name__=="__main__":
    main()
