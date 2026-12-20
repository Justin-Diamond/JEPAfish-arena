"""Run the matched 712-versus-release series and the exact-label comparison."""
import argparse
import sys
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/horizon"
CLASSIC=["--base-engine","release/JEPAfish-v1/JEPAfish-v1.exe","--base-option","Mode=foresight",
         "--base-label","Classic JEPAfish v1"]
NAMED="models/named/named712.nnue"
CASES={
    "hybrid":["--engine","engine/jepa-horizon.exe","--dev-model","models/horizon/cnn712.nnue",
              "--dev-mode","policy","--dev-label","712 CNN forecast 6.5",*CLASSIC],
    "plain":["--engine","engine/jepa-712.exe","--dev-model","models/scale/medium-free.nnue",
             "--dev-mode","tuned","--dev-label","JEPA 712",*CLASSIC],
    "cnn":["--dev-engine","engine/jepa-grid712.exe","--dev-option","EvalFile=../models/horizon/grid712.jpc",
           "--dev-option","Mode=blended","--dev-label","Grid CNN 712",*CLASSIC],
    "named":["--engine","engine/jepa-712.exe","--dev-model",NAMED,
             "--dev-mode","tuned","--dev-label","Named 712",*CLASSIC],
    "exact":["--engine","engine/jepa-named.exe","--dev-model",NAMED,"--dev-mode","exact",
             "--dev-label","Formula 712","--base-model",NAMED,"--base-mode","tuned","--base-label","Named 712"],
}

for name in ("plain","hybrid","cnn","named"):
    args=CASES[name].copy()
    args[args.index(CLASSIC[1])]="models/classic48/JEPAfish-v1.exe"
    args[-1]="Classic JEPAfish 48k"
    CASES[name+"48"]=args

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("cases",nargs="+",choices=CASES.keys())
    cli.add_argument("--games",type=int,default=200)
    cli.add_argument("--jobs",type=int,default=12)
    args=cli.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    for case in args.cases:
        common=["--book","bench/target400.txt","--games",str(args.games),"--seed","712","--jobs",str(args.jobs),
                "--hash","16","--no-adjudication","--max-plies","300","--no-feed"]
        tc=["--nodes","8000"] if case=="exact" else ["--movetime","26"]
        log=OUT/("match-"+case+".log")
        with log.open("w",encoding="utf8") as out:
            code=subprocess.call([sys.executable,"-B","-u","bench/run.py",*CASES[case],*common,*tc],
                                 cwd=ROOT,stdout=out,stderr=subprocess.STDOUT)
        lines=log.read_text(encoding="utf8").splitlines()
        print("\n".join(lines[-12 if code else -1:]),flush=True)
        if code:
            raise SystemExit(code)
