"""Paired comparison of named 712 with two forecast-off versions of the 48k 512."""
from pathlib import Path
import hashlib
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/single"
def main():
    assert (ROOT/"models/scale/small-jepa.nnue").read_bytes()==(ROOT/"models/classic48/JEPAfish-v1.nnue").read_bytes()
    for variant,label in [("jepa","Classic 48k forecast off"),("baseline","Supervised NNUE 512")]:
        net=f"small-{variant}.nnue"
        assert not (ROOT/f"models/scale/{net}.pred").exists()
        path=OUT/f"control-{variant}.log"
        args=["--engine","engine/jepa-712.exe","--dev-model","models/named/named712.nnue",
              "--dev-mode","tuned","--dev-label","Named 712","--base-engine","models/classic48/JEPAfish-v1.exe",
              "--base-option","Mode=tuned","--base-option",f"Model=../scale/{net}","--base-label",label,
              "--book","bench/target400.txt","--games","200","--seed","712","--jobs","12","--movetime","26",
              "--hash","16","--max-plies","300","--no-feed","--no-adjudication"]
        with path.open("w",encoding="utf8") as log:
            status=subprocess.call([sys.executable,"-B","-u","bench/run.py",*args],
                                    cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        print("\n".join(path.read_text(encoding="utf8").splitlines()[-12 if status else -1:]),flush=True)
        if status: raise SystemExit(status)

if __name__=="__main__":
    main()
