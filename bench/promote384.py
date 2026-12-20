"""Install the two equal-size million-game web evaluators together after checking the paired study."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
NETS={"JEPAfish-384.nnue":"models/dozen-million/dozen.nnue",
      "Benchmark-384.nnue":"models/benchmark384-million/benchmark.nnue"}
def read(path):return json.loads(path.read_bytes())
def replace(path,value):
    tmp=path.with_suffix(path.suffix+".staging")
    for j in range(50):
        try:
            tmp.write_bytes(value)
            tmp.replace(path)
            return
        except PermissionError:
            if j==49:raise
            time.sleep(.1)
def promote(wait):
    src=[ROOT/net for net in NETS.values()]
    if wait:
        while not all(net.with_suffix(".json").is_file() for net in src):
            time.sleep(6)
    configs=[read(net.parent/"config.json") for net in src]
    assert all(configs[1][key]==val for key,val in configs[0].items())
    staged={}
    for name,net in zip(NETS,src):
        d=read(net.with_suffix(".json"))
        raw=net.read_bytes()
        assert d["sha256"]==sha256(raw).hexdigest()
        assert d["training_games"]==1000000 and len(d["named_terms"])==12
        assert d["trainable_evaluator_parameters"]==148033 and len(raw)==604452
        assert len(d["history"])==10 and d["selected_epoch"]==min(d["history"],key=lambda x:x["metrics"]["sigmoid_mse"])["epoch"]
        assert ("training_only_predictor_parameters" in d)==name.startswith("JEPAfish")
        staged[ROOT/"public/engine"/name]=raw
    assert len(set(staged.values()))==2
    js=ROOT/"active384.js"
    staged[js]=js.read_bytes().replace(b"JEPAfish 384 (48k)",b"JEPAfish 384 (1M)")
    assert b"JEPAfish 384 (1M)" in staged[js]
    old={path:path.read_bytes() for path in staged}
    try:
        for path,raw in staged.items():
            if old[path]!=raw:replace(path,raw)
        subprocess.run([sys.executable,"-B","engine/test_web384.py","--benchmark"],cwd=ROOT,
                       env=dict(os.environ,OPENBLAS_NUM_THREADS="1"),check=True)
    except BaseException:
        for path,raw in old.items():
            if path.read_bytes()==staged[path] and raw!=staged[path]:replace(path,raw)
        raise
    print("Installed and checked both million-game networks.",flush=True)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--wait",action="store_true")
    promote(parser.parse_args().wait)
