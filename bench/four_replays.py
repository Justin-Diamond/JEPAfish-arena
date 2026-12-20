"""Publish independent 384 OpenBench replays to the local Arena as each match finishes."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import re
import time
from four_judge import finished,ROOT

OUT=ROOT/"public/arena384"
ARCHIVE=ROOT/"runs/four-arena"
CONTROLS=(502,508,513,520)
def write(path,raw):
    tmp=path.with_suffix(".part")
    for n in range(50):
        try:
            tmp.write_bytes(raw)
            tmp.replace(path)
            return
        except PermissionError:
            if n==49:raise
            time.sleep(.1)
def store(name,data):
    raw=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf8")
    write(OUT/(name+".bin"),gzip.compress(raw,compresslevel=5,mtime=0))

def batch(i,check=False):
    trial=json.loads((ROOT/f"runs/match-{i}.json").read_bytes())
    r,c=trial["results"],trial["config"]
    assert r["id"]==i and not r["error"] and r["games"]==c["games"] and r["games"]%10==0
    pilot="JEPAfish 384 (48k)" in (r["dev"],r["base"])
    scope="pilot" if pilot else "calibration" if r["base"].startswith("Stockfish 19 (") else "tournament"
    names=[r["dev"],r["base"]]
    test=dict(id=i,dev=r["dev"],base=r["base"],test_mode="GAMES",games=r["games"],max_games=r["games"],
              finished=True,wins=r["wins"],draws=r["draws"],losses=r["losses"],dev_options=c["dev_mode"],
              base_options=c["base_mode"],tc=c["tc"],btc=c["base_tc"],book_name=c["book"],scope=scope,
              **dict(zip(["LL","LD","DD","DW","WW"],r["penta"])))
    games=[]
    wdl=Counter()
    for g in range(r["games"]//10):
        items=[]
        for n in range(g*10+1,g*10+11):
            item=json.loads((ROOT/f"runs/replays/{i}-{n}.json").read_bytes())
            assert (item["testId"],item["gameNumber"])==(i,n)
            tags=dict(re.findall(r'^\[(White|Black|Result|Opening) "(.+)"\]',item["pgn"],re.M))
            players=names if n%2 else names[::-1]
            assert [tags["White"],tags["Black"]]==players
            value={"1-0":1,"1/2-1/2":.5,"0-1":0}[tags["Result"]]
            wdl[value if n%2 else 1-value]+=1
            games.append(dict(id=f"{i}-{n}",testId=i,gameNumber=n,names=players,result=tags["Result"],opening=tags["Opening"]))
            old=[{},{}]
            changes=[]
            for frame in item.pop("frames"):
                reports=frame["engines"]
                changes.append([[j,e] for j,e in enumerate(reports) if old[j]!=e])
                old=reports
            items.append(dict(item,changes=changes))
        name=f"{i}-{g}"
        if check:assert json.loads(gzip.decompress((OUT/(name+".bin")).read_bytes()))==items
        else:store(name,items)
    assert [wdl[v] for v in [1,.5,0]]==[r["wins"],r["draws"],r["losses"]]
    return {"test":test,"games":games}

def update(check=False):
    OUT.mkdir(exist_ok=True,parents=True)
    manifest=OUT/"index.bin"
    catalogue=json.loads(gzip.decompress(manifest.read_bytes())) if manifest.exists() else []
    seen={item["test"]["id"] for item in catalogue}
    ids=finished()|set(CONTROLS)
    if check:
        assert len(seen)==len(catalogue)==len(ids) and seen==ids
        for item in catalogue:assert batch(item["test"]["id"],True)==item
        print("Verified",len(seen),"matches",sum(len(i["games"]) for i in catalogue),"games")
        return
    if seen-ids:raise ValueError("Unexpected missing completed test")
    for i in sorted(ids-seen):
        catalogue.append(batch(i))
        print("Packed",i,flush=True)
    if ids-seen:
        catalogue.sort(key=lambda row:-row["test"]["id"])
        store("index",catalogue)
    return len(ids)

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    cli.add_argument("--watch",action="store_true")
    args=cli.parse_args()
    while True:
        total=update(args.check)
        if not args.watch or total==131:break
        time.sleep(10)
