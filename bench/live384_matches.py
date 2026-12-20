"""Primary controls compare shared 4/6/8 pre-search and correction to the same evaluator off."""
import argparse
import json
import sys
import subprocess
from structure_matches import audit,ROOT,OUT

CHOICES={'order':('ordering','Shared adaptive order',400),
         'score':('foresight','Shared score correction',400),
         'six':('order6','Shared fixed 6',200),
         'three':('ordering','Three adaptive order',200)}
def match(key):
    mode,name,count=CHOICES[key]
    folder="models/presearch384/"
    shared=folder+"shared384.nnue"
    net=folder+"three384.nnue" if key=="three" else shared
    assert (ROOT/net).read_bytes()==(ROOT/shared).read_bytes()==(ROOT/"models/named/dozen384.nnue").read_bytes()
    args=["--engine","engine/jepa-order384.exe","--dev-model",net,"--dev-mode",mode,"--dev-label",name,
          "--base-model",shared,"--base-mode","tuned","--base-label","384 forecast off",
          "--book","bench/target400.txt","--games",str(count),"--seed","6512","--jobs","12","--hash","16",
          "--max-plies","300","--no-adjudication","--no-feed","--movetime","26"]
    path=OUT/f"live384-{key}.log"
    with path.open("x",encoding="utf8") as log:
        status=subprocess.call([sys.executable,"-B","-u","bench/run.py",*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    rows=path.read_text(encoding="utf8").splitlines()
    print("\n".join(rows[-15 if status else -1:]),flush=True)
    if status: raise SystemExit(status)
    data=json.loads(rows[-1])
    assert data["games"]==count and not data["error"]
    return data["id"]


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("cases",nargs="+",choices=CHOICES)
    ids=[match(k) for k in cli.parse_args().cases]
    for i in ids: audit(i)
