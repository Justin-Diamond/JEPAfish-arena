"""Evaluate the final twelve-label screen without changing the leaderboard."""
import argparse
import json
import time
import subprocess
import sys
from named_matches import OUT, ROOT
from structure_matches import audit

SHARED="models/presearch12/shared520.nnue"
THREE="models/presearch12/three520.nnue"
OFF="models/named/dozen.nnue"
MODES={"off":("ordering","tuned","Adaptive order","Forecast off"),
       "six":("order6","tuned","Six-ply order","Forecast off"),
       "specialists":("ordering","ordering","Adaptive order","Three heads"),
       "bias":("foresight","tuned","Score adjustment","Forecast off")}


def options(case):
    if case in MODES:
        dev,base,a,b=MODES[case]
        assert (ROOT/SHARED).read_bytes()==(ROOT/THREE).read_bytes()==(ROOT/OFF).read_bytes()
        return ["--engine","engine/jepa-presearch.exe","--dev-model",SHARED,"--dev-mode",dev,
                "--dev-label",a,"--base-model",THREE if case=="specialists" else SHARED,
                "--base-mode",base,"--base-label",b]
    if case=="ten":
        return ["--engine","engine/jepa-520.exe","--dev-model",OFF,"--dev-mode","tuned",
                "--dev-label","Twelve 520","--base-model","models/named/structure-nq.nnue",
                "--base-mode","tuned","--base-label","Merged ten 520"]
    if case.startswith("cnn"):
        return ["--engine","engine/jepa-520.exe","--dev-model",OFF,"--dev-mode","tuned",
                "--dev-label","Twelve 520","--base-engine","engine/jepa-grid712.exe",
                "--base-option","EvalFile=../models/dozen-cnn/"+case+".jpc","--base-option","Mode=blended",
                "--base-label","Grid CNN "+case[3:]]
    return ["--engine","engine/jepa-"+case+".exe","--dev-model","models/named/dozen"+case+".nnue",
            "--dev-mode","tuned","--dev-label","Twelve "+case,"--base-engine","engine/jepa-520.exe",
            "--base-option","Model=../"+OFF,"--base-option","Mode=tuned","--base-label","Twelve 520"]


def play(case):
    path=OUT/f"dozen-{case}.log"
    if path.exists(): raise FileExistsError(path)
    if case.startswith("cnn") or case.isnumeric():
        expected=ROOT/("models/dozen-cnn/"+case+".jpc" if case.startswith("cnn") else "models/named/dozen"+case+".json")
        for i in range(480):
            if expected.exists(): break
            time.sleep(1)
        assert expected.exists()
    games=60 if case.startswith("cnn") else 200
    args=[*options(case),"--book","bench/target400.txt","--games",str(games),"--seed","6512","--jobs","12",
          "--hash","16","--no-adjudication","--max-plies","300","--no-feed","--movetime","26"]
    with path.open("w",encoding="utf8") as log:
        status=subprocess.call([sys.executable,"-B","-u","bench/run.py",*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    rows=path.read_text(encoding="utf8").splitlines()
    print("\n".join(rows[-12 if status else -1:]),flush=True)
    if status: raise SystemExit(status)
    data=json.loads(rows[-1])
    assert data["games"]==games and not data["error"]
    return data["id"]


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("cases",nargs="+",choices=["ten","712","384","cnn512","cnn712",*MODES])
    ids=[play(case) for case in p.parse_args().cases]
    for i in ids: audit(i)
