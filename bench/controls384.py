"""Paired 48k label and piece-square ablations. Unlabeled readout rows are never reported."""
from dozen_arena import ROOT, OUT, SMALL, ENGINE, MODELS, digest
import argparse
import json
import os
import subprocess
import sys

NO_LABEL="models/named/unlabeled384.nnue"
ARMS={"labels":(ENGINE,NO_LABEL,"384 without concept labels"),
      "neural":("engine/jepa-norules384.exe",NO_LABEL,"384 without labels or rules"),
      "rules":("engine/jepa-norules384.exe",MODELS[SMALL],"384 labels without rules")}
def match(key,jobs):
    exe,model,name=ARMS[key]
    path=OUT/("control-"+key+".log")
    if not path.exists():
        cmd=[sys.executable,"-B","-u","bench/run.py","--engine",ENGINE,"--dev-model",MODELS[SMALL],
             "--dev-mode","tuned","--dev-label",SMALL,"--base-label",name,
             "--base-engine",exe,"--base-option","Model=../"+model,"--base-option","Mode=tuned",
             "--book","bench/target400.txt","--seed","6512","--hash","16","--games","200",
             "--jobs",str(jobs),"--max-plies","300","--no-adjudication","--no-feed","--movetime","26"]
        with path.open("x",encoding="utf8") as log:
            subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    r=json.loads(path.read_text(encoding="utf8").splitlines()[-1])
    t=json.loads((ROOT/f"runs/match-{r['id']}.json").read_bytes())
    assert r==t["results"] and not r["error"] and r["games"]==200 and r["base"]==name
    assert t["sha256"]==dict(dev=digest(MODELS[SMALL]),base=digest(exe),engine=digest(ENGINE),
                              base_Model=digest(model),book=digest("bench/target400.txt"))
    print(r,flush=True)
    return t

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--jobs",type=int,default=4)
    args=cli.parse_args()
    runs=[match(key,args.jobs) for key in ARMS]
    assert all(m["openings"]==runs[0]["openings"] for m in runs)
    for m in runs:
        n=m["results"]["id"]
        check=subprocess.check_output([sys.executable,"-B","bench/audit.py",str(n)],cwd=ROOT)
        (OUT/f"{n}.verified").write_bytes(check)
        print(check.decode(),flush=True)
