"""Update the Arena's training display and verified results independently of game workers."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from four_arena import ROOT, OUT, NETS, LARGE
from four_judge import finished
from four_replays import write, OUT as WEB

def status():
    result=[]
    for name,network in NETS.items():
        source=ROOT/network
        folder=source.parent
        epochs=len(list(folder.glob("epoch-*.pt"))) if folder.exists() else 0
        row=dict(name=name,parameters=400921 if name==LARGE else 148033,
                 epochs=epochs,total=10,state="Queued")
        if source.with_suffix(".json").is_file():
            meta=json.loads(source.with_suffix(".json").read_bytes())
            assert meta["training_games"]==1000000
            row.update(state="Trained",epoch=meta["selected_epoch"],
                       validationMAE=round(meta["metrics"]["mae_pawns"]*100,3))
        elif folder.exists() and (folder/"progress.json").exists():
            state=json.loads((folder/"progress.json").read_bytes()).get("status")
            row["state"]="Queued" if state=="queued" else "Training"
        result.append(row)
    return result

def current():
    data=json.loads((OUT/"dashboard.json").read_bytes())
    data.pop("replayCache",None)
    data["training"]=status()
    for item in data["rows"]:
        if item["name"] in NETS and not item.get("parameters"):
            item["parameters"]=400921 if item["name"]==LARGE else 148033
    WEB.mkdir(exist_ok=True,parents=True)
    write(WEB/"standings.json",json.dumps(data,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode())
    print(time.strftime("%H:%M:%S"),data["counts"]["newPairings"],data["counts"]["judgedGames"],
          [x["epochs"] for x in data["training"]],flush=True)
    return data["dashboardComplete"]

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--watch",action="store_true")
    opts=cli.parse_args()
    old=None
    while True:
        sig=(len(finished()),len(list((OUT/"judge").glob("*.verified"))),str(status()))
        if sig!=old:
            result=subprocess.run([sys.executable,"-B","bench/four_telemetry.py"],cwd=ROOT,
                env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1"))
            if result.returncode:
                if not opts.watch:raise SystemExit(result.returncode)
                time.sleep(30)
                continue
            done=current()
            old=sig
            if done:break
        if not opts.watch:break
        time.sleep(25)
