"""Run the two six-horizon heads against each other after verifying the separate exports."""
from remaining384 import ROOT,run,wait
from pathlib import Path
import json
import sys

def verify():
    sys.path.insert(0,str(ROOT/"engine"))
    import oracle384
    path=ROOT/"models/oracle-benchmark384/live.nnue"
    meta=json.loads(path.with_name("live.json").read_bytes())
    assert path.read_bytes()==(ROOT/"models/benchmark384-million/benchmark.nnue").read_bytes()
    assert meta
    oracle384.MODEL=path
    oracle384.verify(path)

if __name__=="__main__":
    wait("models/oracle-benchmark384/live.json")
    wait("models/oracle384/live.json")
    verify()
    assert run("oracle-heads","bench/search384_matches.py","oraclebench","--jobs","2")
