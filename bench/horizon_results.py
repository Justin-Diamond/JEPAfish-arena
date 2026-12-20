"""Audit and export local forecast, named-channel and classic head-to-head matches."""
from collections import Counter
from pathlib import Path
import argparse
import csv
import json
import random
import re
import time
from scale_results import ROOT, RUNS, digest

OUT=RUNS/"horizon"
SERIES=range(448,460)
NETS={"named712.nnue":"named","medium-free.nnue":"scale","cnn712.nnue":"horizon"}


def verify_files(root,trial):
    c=trial["config"]
    paths={"book":root/"bench/target400.txt"}
    if c["engine"]:
        paths["engine"]=root/"engine"/c["engine"]
    for side in ("dev","base"):
        name=c[side+"_model"]
        if name:
            paths[side]=root/"models"/NETS[name]/name
            if name=="cnn712.nnue":
                paths[side+"_policy"]=paths[side].with_suffix(".nnue.policy")
        elif side=="base":
            folder=root/("models/classic48" if c["base_label"].endswith("48k") else "release/JEPAfish-v1")
            paths.update(base=folder/"JEPAfish-v1.exe",base_Model=folder/"JEPAfish-v1.nnue",
                         base_Model_pred=folder/"JEPAfish-v1.nnue.pred")
            assert c["base_config"]["Mode"]=="foresight"
        else:
            paths.update(dev=root/"engine/jepa-grid712.exe",dev_EvalFile=root/"models/horizon/grid712.jpc")
            assert c["dev_config"]["Mode"]=="blended"
    assert {key:digest(path) for key,path in paths.items()}==trial["sha256"]
    assert c["games"]==200 and c["seed"]==712 and c["no_adjudication"] and c["max_plies"]==300
    assert c["hash"]==16 and c["jobs"]==12 and c["tc"]==c["base_tc"]
    names=[s.partition("|")[0].strip() for s in paths["book"].read_text(encoding="utf-8-sig").splitlines()
           if s.strip() and not s.startswith("#")]
    random.Random(712).shuffle(names)
    assert names[:100]==trial["openings"] and len(set(names[:100]))==100
    return paths


def score(root,test):
    trial=json.loads((root/f"runs/match-{test}.json").read_bytes())
    verify_files(root,trial)
    c,r=trial["config"],trial["results"]
    assert r["id"]==test and not r["error"]
    assert r["tc"]==c["tc"]==("MT=20" if test==448 else "N=8000" if test==455 else "MT=26")
    assert len(trial["pairs"])==100
    outcomes=Counter(v for p in trial["pairs"] for v in p["dev_points"])
    assert [outcomes[v] for v in (1,.5,0)]==[r[k] for k in ("wins","draws","losses")]
    pairs=Counter(int(sum(p["dev_points"])*2) for p in trial["pairs"])
    assert [pairs[i] for i in range(5)]==r["penta"]
    lo,elo,hi=r.get("openbench_elo_lower_point_upper",(None,None,None))
    row=dict(id=test,candidate=r["dev"],opponent=r["base"],limit=r["tc"],games=200,
             wins=r["wins"],draws=r["draws"],losses=r["losses"],
             score_pct=(r["wins"]+.5*r["draws"])/2,elo=elo,lo=lo,hi=hi)
    return trial,row


def collect(test):
    trial,row=score(ROOT,test)
    c=trial["config"]
    stats=[Counter(),Counter()]
    games=[]
    for n in range(200):
        replay=json.loads((RUNS/f"replays/{test}-{n+1}.json").read_bytes())
        assert (replay["testId"],replay["gameNumber"])==(test,n+1)
        pgn=replay["pgn"].strip()
        h=dict(re.findall(r'^\[(\w+) "(.*)"\]$',pgn,re.M))
        assert h["Opening"]==trial["openings"][n//2]
        assert [h["White"],h["Black"]]==[row["candidate"],row["opponent"]][::(-1 if n%2 else 1)]
        assert h["Event"]==f"OpenBench {test}" and int(h["Round"])==n+1 and h["SearchLimit"]==row["limit"]
        w={"1-0":1,"0-1":0,"1/2-1/2":.5}[h["Result"]]
        assert (1-w if n%2 else w)==trial["pairs"][n//2]["dev_points"][n%2]
        games.append(pgn)
        for ply,frame in enumerate(replay["frames"][:-1]):
            e=frame["engines"][ply%2]
            if not e: continue
            s=(n+ply)%2
            k=("dev","base")[s]
            assert e["ply"]==ply and e["mode"]==c[k+"_mode"]
            if e["mode"] in ("policy","six"):
                assert e["policyHorizon"]==(6.5 if e["mode"]=="policy" else 6)
            stats[s].update(moves=1,nodes=e["nodes"],depth=e["depth"],seldepth=e["seldepth"],
                            uci_ms=e["timeMs"],calls=e.get("policyCalls",0),active=int(e.get("policyCalls",0)>0))
    for idx,k in enumerate(("dev","base")):
        t=stats[idx]
        count=t["moves"]
        for f in ("nodes","uci_ms"):
            assert t[f]==sum(p[k+"_"+f] for p in trial["pairs"])
        wall=sum(p[k+"_wall_ns"] for p in trial["pairs"])/1e6
        row[k+"_moves"]=count
        for key in ("depth","seldepth","nodes","uci_ms"):
            row[k+"_"+key]=round(t[key]/count,4)
        row[k+"_wall_ms"]=round(wall/count,4)
        row[k+"_wall_nps"]=round(t["nodes"]*1000/wall)
        row[k+"_uci_nps"]=round(t["nodes"]*1000/t["uci_ms"])
        policy=c[k+"_mode"] in ("policy","six")
        row[k+"_calls"]=round(t["calls"]/count,4) if policy else None
        row[k+"_active_pct"]=round(t["active"]*100/count,3) if policy else None
        if policy: assert t["calls"]>0
    return row,games


def verify(root):
    folder=root/"runs/horizon"
    results=json.loads((folder/"results.json").read_bytes())
    assert [r["id"] for r in results["matches"]]==list(SERIES)
    assert digest(folder/"games.pgn")==results["pgn_sha256"]
    assert (folder/"games.pgn").read_text(encoding="utf8").count('[Event "OpenBench ')==2400
    assert digest(folder/"results.csv")==results["csv_sha256"]
    for row in results["matches"]:
        n=row["id"]
        _,expected=score(root,n)
        assert all(row[k]==v for k,v in expected.items())
        assert f"#{n} verified 200 legal games" in (folder/f"audit-{n}.txt").read_text(encoding="utf8")
    print("Verified 12 trials and 2400 additional games")


def main(wait):
    rows=[]
    games=[]
    for n in SERIES:
        start=time.monotonic()
        path=OUT/f"audit-{n}.txt"
        while wait and not path.exists() and time.monotonic()-start<420:
            time.sleep(2)
        assert f"#{n} verified 200 legal games" in path.read_text(encoding="utf8")
        row,pg=collect(n)
        rows.append(row)
        games.extend(pg)
        print(n,row["score_pct"],row["dev_depth"],row["base_depth"],flush=True)
    (OUT/"games.pgn").write_text("\n\n".join(games)+"\n",encoding="utf8")
    with (OUT/"results.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    result=dict(matches=rows,pgn_sha256=digest(OUT/"games.pgn"),csv_sha256=digest(OUT/"results.csv"))
    (OUT/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    verify(ROOT)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--wait",action="store_true")
    main(parser.parse_args().wait)
