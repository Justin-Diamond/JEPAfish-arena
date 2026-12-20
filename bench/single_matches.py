"""Matched local OpenBench controls for the 48k named evaluator."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/single"
SHARED="models/single/named712.nnue"
TESTS={
    "three":("models/single/three712.nnue","foresight","Three predictors"),
    "six":(SHARED,"fixedsix","One fixed 6"),
    "off":("models/named/named712.nnue","tuned","No live forecast"),
}


def run(name, games, jobs):
    model,mode,label=TESTS[name]
    args=["--engine","engine/jepa-single.exe","--dev-model",SHARED,
          "--dev-mode","foresight","--dev-label","One adaptive",
          "--base-model",model,"--base-mode",mode,"--base-label",label,
          "--book","bench/target400.txt","--games",str(games),"--seed","6512","--jobs",str(jobs),
          "--hash","16","--no-adjudication","--max-plies","300","--no-feed","--movetime","26"]
    path=OUT/(name+".log")
    with path.open("w",encoding="utf8") as log:
        code=subprocess.call([sys.executable,"-B","-u","bench/run.py",*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    lines=path.read_text(encoding="utf8").splitlines()
    print("\n".join(lines[-14 if code else -1:]),flush=True)
    if code: raise SystemExit(code)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cases",nargs="+",choices=TESTS.keys())
    parser.add_argument("--jobs",default=12,type=int)
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True,parents=True)
    for case in args.cases:
        run(case,400 if case=="three" else 200,args.jobs)
