"""Summarize the exploratory and fresh-opening matches with opening-paired uncertainty."""
from pathlib import Path
import json
import math
import numpy as np
import chess
from strength import Elo

ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/"runs/scale"


def load(n):
    trial=json.loads((ROOT/f"runs/match-{n}.json").read_bytes())
    assert trial["results"]["id"]==n and not trial["results"]["error"]
    return trial


def totals(ids):
    trials=[load(n) for n in ids]
    cfg=trials[0]["config"]
    pairs={}
    penta=np.zeros(5,dtype=np.int64)
    w=d=l=0
    for trial in trials:
        c=trial["config"]
        assert all(c[k]==cfg[k] for k in ("tc","dev_model","base_model","dev_mode","base_mode","jobs","hash"))
        assert c["tc"]=="MT=20"
        for key,value in trials[0]["sha256"].items():
            if key!="book":
                assert value==trial["sha256"][key]
        book={}
        for row in (ROOT/"bench"/c["book"]).read_text(encoding="utf-8-sig").splitlines():
            if not row.strip() or row.startswith("#"):
                continue
            label,moves=row.split("|",1)
            b=chess.Board()
            for san in moves.split():
                b.push_san(san)
            book[label.strip()]=" ".join(b.fen().split()[:4])
        for pair in trial["pairs"]:
            key=book[pair["opening"]]
            assert key not in pairs
            pairs[key]=sum(pair["dev_points"])/2
        r=trial["results"]
        penta+=np.array(r["penta"])
        w+=r["wins"]
        d+=r["draws"]
        l+=r["losses"]
    n=w+d+l
    score=(w+d*.5)/n
    assert n==2*len(pairs) and abs(np.mean(list(pairs.values()))-score)<1e-9
    return dict(ids=ids,games=n,wins=w,draws=d,losses=l,score=score,pairs=len(pairs),
                elo_lower_point_upper=[round(float(x),2) for x in Elo(penta.tolist())]),pairs


def compare(wide,small):
    # Score changes in percentage points. Resample a given opening for all
    # versions together, retaining both colors within each observation.
    assert wide.keys()==small.keys()
    changes=np.array([wide[k]-small[k] for k in sorted(wide)])*100
    rng=np.random.default_rng(10471)
    means=rng.choice(changes,(10000,len(changes)),replace=True).mean(1)
    return dict(pairs=len(wide),score_gap_pp=round(float(changes.mean()),3),
                paired_95_pp=np.quantile(means,[.025,.975]).round(3).tolist())


def summarize():
    out={"method":"OpenBench pentanomial intervals within a comparison. Between-comparison intervals resample the same openings jointly, 10000 times. Results are exploratory and unadjusted for selection."}
    out["large_joint"],joint=totals([419])
    out["small_initial"],small=totals([424])
    out["free_initial"],free=totals([421])
    out["joint_width_interaction"]=compare(joint,small)
    out["free_confirmation"],fc=totals([430])
    out["small_confirmation"],sc=totals([431])
    out["free_pooled"],all_free=totals([421,430])
    out["small_pooled"],all_small=totals([424,431])
    out["free_vs_small_gap"]=compare(all_free,all_small)
    out["confirmation_free_vs_small_gap"]=compare(fc,sc)
    assert small.keys()==free.keys()
    print(json.dumps(out,indent=2))
    (RUN/"summary.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    summarize()
