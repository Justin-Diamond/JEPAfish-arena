"""Direct CNN size comparison with two match workers."""
import json
import sys
import subprocess
from structure_matches import audit,ROOT,OUT

if __name__=="__main__":
    path=OUT/"dozen-grid.log"
    args=["--book","bench/target400.txt","--seed","6512","--jobs","2","--games","100","--hash","16",
          "--max-plies","300","--no-feed","--movetime","26","--no-adjudication"]
    for side,width in (('dev',712),('base',512)):
        prefix="--"+side+"-"
        args.extend([prefix+"engine","engine/jepa-grid712.exe",prefix+"label",f"Grid CNN {width}",
                     prefix+"option",f"EvalFile=../models/dozen-cnn/cnn{width}.jpc",prefix+"option","Mode=blended"])
    with path.open("x",encoding="utf8") as log:
        code=subprocess.call([sys.executable,"-B","-u","bench/run.py",*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    result=path.read_text(encoding="utf8").splitlines()
    print("\n".join(result[-10 if code else -1:]),flush=True)
    if code: raise SystemExit(code)
    audit(json.loads(result[-1])["id"])
