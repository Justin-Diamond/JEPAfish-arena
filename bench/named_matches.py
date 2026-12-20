"""Run the matched width and alternative horizon experiments with OpenBench."""
from pathlib import Path
import argparse
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/single"
MODEL="models/single/named712.nnue"
WIDTH=["--engine","engine/jepa-520.exe","--dev-model","models/named/named520.nnue",
       "--dev-mode","tuned","--dev-label","Named 520","--base-engine","engine/jepa-712.exe",
       "--base-option","Model=../models/named/named712.nnue","--base-option","Mode=tuned","--base-label","Named 712"]
DRIFT=["--engine","engine/jepa-drift.exe","--dev-model",MODEL,"--base-model",MODEL,
       "--dev-mode","drift","--dev-label","JEPA change"]
CASES={"width":WIDTH,"nodes":WIDTH,
       "ten":["--engine","engine/jepa-520.exe","--dev-model","models/named/named10.nnue",
              "--dev-mode","tuned","--dev-label","520 ten concepts",
              "--base-model","models/named/named520.nnue","--base-mode","tuned","--base-label","520 four concepts"],
       "classic":[*WIDTH[:8],"--base-engine","models/classic48/JEPAfish-v1.exe","--base-option",
                  "Mode=foresight","--base-label","Classic JEPAfish 48k"],
       "drift6":[*DRIFT,"--base-mode","fixedsix","--base-label","One fixed 6"],
       "driftcaps":[*DRIFT,"--base-mode","foresight","--base-label","One adaptive"]}


def run(name,jobs):
    tc=["--nodes","16000"] if name=="nodes" else ["--movetime","26"]
    args=[*CASES[name],"--book","bench/target400.txt","--games","400" if name in ("width","classic") else "200",
          "--seed","6512","--jobs",str(jobs),"--hash","16","--no-adjudication","--max-plies","300",
          "--no-feed",*tc]
    path=OUT/(name+".log")
    with path.open("w",encoding="utf8") as log:
        code=subprocess.call([sys.executable,"-B","-u","bench/run.py",*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    lines=path.read_text(encoding="utf8").splitlines()
    print("\n".join(lines[-14 if code else -1:]),flush=True)
    if code: raise SystemExit(code)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cases",nargs="+",choices=CASES.keys())
    parser.add_argument("--jobs",default=12,type=int)
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True,parents=True)
    for case in args.cases:
        run(case,args.jobs)
