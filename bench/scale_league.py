"""Balanced 6-player subset of the scaling pilot, with paired-opening inference."""
import argparse
from collections import Counter
import itertools
import json
import math
import re
import time

import numpy as np
from scale_results import RUNS, OUT, digest, verify

MODELS={"S":"small-baseline","T":"small-jepa","U":"medium-free","V":"medium-baseline",
        "F":"large-free","L":"large-baseline"}
NAMES={"S":"NNUE 512","T":"JEPA 512","U":"JEPA 712","V":"NNUE 712","F":"JEPA 912","L":"NNUE 912"}
KEYS=list(NAMES)
IDS={424:"TS",435:"UV",421:"FL",436:"US",432:"FS",427:"LS",
     439:"UF",440:"UT",441:"FT",442:"VL",443:"VS",444:"UL",445:"FV",446:"VT",447:"LT"}
assert set(map(frozenset,IDS.values()))==set(map(frozenset,itertools.combinations(KEYS,2)))


def relative(points):
    """Fit natural-log strengths for an equal number of games per opponent."""
    values=np.zeros_like(points,dtype=float)
    for _ in range(45):
        expected=(1/(1+np.exp(values[:,None,:]-values[:,:,None]))).sum(2)-.5
        error=points-expected
        if np.max(abs(error))<1e-9:
            break
        values+=error*(4/len(KEYS))
    assert np.max(abs(error))<1e-7
    return (values-values[:,:1])*(400/math.log(10))


def read(n,wait):
    t=time.monotonic()
    while True:
        try:
            trial=json.loads((RUNS/f"match-{n}.json").read_bytes())
            if trial.get("results"):
                return trial
        except (FileNotFoundError,json.JSONDecodeError):
            pass
        if not wait:
            return None
        if time.monotonic()-t>240:
            raise TimeoutError(n)
        time.sleep(2)


def write(rows,counts,matrix,pgn,openings,preview):
    out=OUT/"preview" if preview else OUT
    out.mkdir(exist_ok=True,parents=True)
    ratings=np.zeros(6)
    limits=np.zeros((2,6))
    if not preview:
        assert len(pgn)==1500 and len(rows)==15 and np.all(matrix.sum(1)==30)
        # Each observation includes all 30 games from one opening. A sampled
        # block always contains both colors from all 15 engine pairs.
        samples=np.random.default_rng(712).multinomial(50,np.full(50,1/50),size=10000)
        ratings=relative(matrix.sum(axis=0,keepdims=True)/100)[0]
        limits=np.quantile(relative(samples@matrix/100),[.025,.975],axis=0)
    standings=[]
    for i,k in enumerate(KEYS):
        c=counts[k]
        n=c["wins"]+c["draws"]+c["losses"]
        assert preview or n==500
        pts=c["wins"]+c["draws"]*.5
        assert abs(pts-matrix[:,i].sum())<1e-8
        moves=c["moves"]
        standings.append(dict(key=k,name=NAMES[k],wins=c["wins"],draws=c["draws"],losses=c["losses"],
                              points=pts,score=round(100*pts/n,3) if n else 0,elo=round(float(ratings[i]),2),
                              lo=round(float(limits[0,i]),2),hi=round(float(limits[1,i]),2),
                              parameters=c["params"],depth=round(c["depth"]/max(moves,1),3),
                              ms=round(c["wall"]/1e6/max(moves,1),3),nodes=round(c["nodes"]/max(moves,1)),
                              uci_nps=round(1000*c["nodes"]/max(c["uci"],1))))
    standings.sort(key=lambda x:-x["points"])
    for r in standings:
        r["rank"]=1+sum(x["points"]>r["points"] for x in standings)
    (out/"league.pgn").write_text("\n\n".join(pgn)+"\n",encoding="utf8")
    report=dict(preview=preview,games=len(pgn),matches=rows,standings=standings,
                openings=openings,sha256=digest(out/"league.pgn"),
                method="First 50 pairs of each matched 20 ms trial. Joint logistic fit relative to NNUE 512. "
                       "10000 bootstrap draws resample full opening blocks. Wall time includes UCI overhead.")
    (out/"league.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Saved",out,len(pgn),flush=True)


def main(wait=False,preview=False):
    matrix=np.zeros((50,6))
    counts={k:Counter() for k in KEYS}
    openings=[]
    games,rows=[],[]
    for n,pair in IDS.items():
        trial=read(n,wait)
        if not trial:
            if preview:
                break
            raise ValueError(f"Test {n} incomplete")
        cfg=trial["config"]
        assert cfg["tc"]==cfg["base_tc"]=="MT=20" and not trial["results"]["error"]
        assert cfg["hash"]==16 and cfg["jobs"]==12 and cfg["games"]>=100
        assert cfg["no_adjudication"] and cfg["max_plies"]==300
        players=verify(trial)
        for k,side in zip(pair,("dev","base")):
            spec=players[side]
            assert spec["model"]=="scale/"+MODELS[k]+".nnue" and spec["mode"]=="tuned"
            counts[k]["params"]=spec["active_parameters"]
        if not openings:
            openings=trial["openings"][:50]
            assert len(set(openings))==50
        assert trial["openings"][:50]==openings
        scores=Counter()
        for j,r in enumerate(trial["pairs"][:50]):
            assert r["opening"]==openings[j]
            for k,side in zip(pair,("dev","base")):
                counts[k].update(nodes=r[side+"_nodes"],wall=r[side+"_wall_ns"],uci=r[side+"_uci_ms"])
            for turn,points in enumerate(r["dev_points"]):
                game=2*j+turn+1
                replay=json.loads((RUNS/"replays"/f"{n}-{game}.json").read_bytes())
                pgn=replay["pgn"].strip()
                h=dict(re.findall(r'^\[(\w+) "(.*)"\]$',pgn,re.M))
                sides=[cfg[s+"_label"] for s in ("dev","base")]
                assert [h["White"],h["Black"]]==(sides[::-1] if turn else sides)
                assert h["Event"]==f"OpenBench {n}" and int(h["Round"])==game and h["Opening"]==openings[j]
                white={"1-0":1,"1/2-1/2":.5,"0-1":0}[h["Result"]]
                assert points==(1-white if turn else white)
                for ply,frame in enumerate(replay["frames"][:-1]):
                    e=frame["engines"][ply%2]
                    if e:
                        counts[pair[(ply+turn)%2]].update(moves=1,depth=e["depth"],reported_nodes=e["nodes"])
                scores[points]+=1
                games.append(pgn)
                for k,score in zip(pair,(points,1-points)):
                    matrix[j,KEYS.index(k)]+=score
                    counts[k][{1:"wins",.5:"draws",0:"losses"}[score]]+=1
        for k in pair:
            assert counts[k]["nodes"]==counts[k]["reported_nodes"]
        rows.append(dict(id=n,whiteFirst=pair[0],blackFirst=pair[1],wins=scores[1],draws=scores[.5],
                         losses=scores[0],points=scores[1]+.5*scores[.5]))
        print(n,pair,rows[-1]["points"],flush=True)
        if wait and n==427:
            write(rows,counts,matrix,games,openings,True)
    write(rows,counts,matrix,games,openings,preview)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wait",action="store_true")
    p.add_argument("--preview",action="store_true")
    args=p.parse_args()
    main(args.wait,args.preview)
