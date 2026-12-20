"""Exploratory nearest training-board coverage for the 48k neural-only trial.

Compare exactly the active features seen from the moving side's point of view.
The second view is a one-to-one transformation, so Jaccard similarity is
identical for one view and the union of both. No score or move is used in
selecting the neighbours. Maximise over valid training starts, excluding the
four held-out shards and each game's last four target-only rows.
"""
import argparse
import hashlib
import json
from pathlib import Path

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "runs/super384/neural-panel.json"
OUTPUT = PANEL.with_name("familiarity48.json")
SHARDS = [ROOT / f"data/shard{i:03d}.npz" for i in range(4,100)]
META = ROOT / "models/named/dozen384.json"


def features(fen):
    b = chess.Board(fen)
    if b.turn == chess.BLACK:
        b = b.mirror()
    return {int(not p.color)*384+(p.piece_type-1)*64+square for square,p in b.piece_map().items()}


def coverage(rows):
    targets=[features(r["fen"]) for r in rows]
    indicators=np.zeros((769,len(rows)),dtype=np.uint8)
    for j,t in enumerate(targets):
        indicators[list(t),j]=1
    sizes=indicators.sum(0,dtype=np.int16)
    assert len(rows)==500
    peak=np.zeros(len(rows),dtype=np.float32)
    winners=[None]*len(rows)
    seen=0
    transform=np.arange(769)
    transform[:768]=((transform[:768]+384)%768)^56
    for i,path in enumerate(SHARDS,4):
        with np.load(path) as f:
            ix=f["valid"]
            x=f["x"][ix].astype(np.int16)
            flip=f["y"][ix,9].astype(bool)
        x[flip]=transform[x[flip]]
        seen+=len(x)
        for start in range(0,len(x),3072):
            sample=x[start:start+3072]
            overlap=indicators[sample[:,0]]
            for col in sample.T[1:]:
                overlap+=indicators[col]
            union=(sample!=768).sum(1,dtype=np.int16)[:,None]+sizes-overlap
            fraction=np.divide(overlap,union,dtype=np.float32)
            peakHere=fraction.max(0)
            for j in np.flatnonzero(peakHere>peak):
                k=int(np.argmax(fraction[:,j]))
                winners[j]=[i,int(ix[start+k]),int(overlap[k,j]),int(union[k,j])]
            np.maximum(peak,peakHere,out=peak)
        if i%10==9: print(i,seen,flush=True)
    assert seen==json.loads(META.read_bytes())["training_positions"]==2583267
    return winners


def summarize(rows,winners):
    assert len(rows)==len(winners)==500
    for i in set(item[0] for item in winners):
        assert 4<=i<100
        with np.load(SHARDS[i-4]) as f:
            x,y,valid=f["x"],f["y"],set(f["valid"])
        for r,(s,k,m,n) in zip(rows,winners):
            if s!=i: continue
            assert k in valid
            board=features(r["fen"])
            neighbor={int(a) for a in x[k] if a!=768}
            if y[k,9]:neighbor={((a+384)%768)^56 for a in neighbor}
            assert m==len(board & neighbor) and n==len(board | neighbor)
    sim=np.array([m/n for _,_,m,n in winners])
    ply=np.array([r["ply"] for r in rows])
    loss=lambda name:np.array([r["players"][name]["loss_cp"] for r in rows])
    a,b=loss("neural"),loss("blend")
    delta=a-b
    rng=np.random.default_rng(1303)
    def stats(group):
        d=delta[group]
        samples=d[rng.integers(len(d),size=(5000,len(d)))].mean(1)
        q=lambda x:[round(float(f),3) for f in np.percentile(x,[2.5,97.5])]
        return dict(n=len(d),similarity=[float(sim[group].min()),float(sim[group].max())],
                    medianPly=float(np.median(ply[group])),neural=float(a[group].mean()),
                    blend=float(b[group].mean()),delta=float(d.mean()),ci=q(samples),
                    better=int((d<0).sum()),worse=int((d>0).sum()),
                    neural100=int((a[group]>=100).sum()),blend100=int((b[group]>=100).sum())),samples
    out={"exact":int((sim==1).sum())}
    def groups(prefix,order):
        samples=[]
        for i,g in enumerate(np.array_split(order,4)):
            out[prefix+str(i+1)],s=stats(g)
            samples.append(s)
        dif=samples[0]-samples[-1]
        out[prefix+"difference"]=[round(float(out[prefix+"1"]["delta"]-out[prefix+"4"]["delta"]),3),
                                  *np.percentile(dif,[2.5,97.5]).round(3).tolist()]
    groups("quartile",np.argsort(sim,kind="stable"))
    # Compare within narrow blocks of game progress as a sensitivity check.
    order=np.argsort(ply,kind="stable").reshape(-1,20)
    strata=np.take_along_axis(order,sim[order].argsort(axis=1,kind="stable"),axis=1)
    groups("byPly",strata.reshape(-1,4,5).transpose(1,0,2).reshape(-1))
    return out


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    check=cli.parse_args().check
    rows=json.loads(PANEL.read_bytes())["boards"]
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [PANEL,META,*SHARDS]}
    if check:
        saved=json.loads(OUTPUT.read_bytes())
        assert hashes==saved["hashes"]
        winners=saved["winners"]
    else:
        winners=coverage(rows)
    summary=summarize(rows,winners)
    if check:assert summary==saved["summary"]
    else:OUTPUT.write_text(json.dumps(dict(hashes=hashes,winners=winners,summary=summary))+"\n",encoding="utf8")
    print(summary)
