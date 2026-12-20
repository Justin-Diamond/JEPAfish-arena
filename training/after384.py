"""Train the three matched controls once the JEPA checkpoint is complete."""
from pathlib import Path
import json
import subprocess
import time
import sys

root=Path(__file__).resolve().parents[1]
meta=root/"models/dozen-million/dozen.json"
if __name__=="__main__":
    deadline=time.monotonic()+3600
    while not meta.is_file():
        if time.monotonic()>=deadline:raise TimeoutError(meta)
        time.sleep(3)
    time.sleep(4)
    d=json.loads(meta.read_bytes())
    assert d["training_games"]==1000000 and d["trainable_evaluator_parameters"]==148033
    subprocess.run([sys.executable,"-B","-u","training/benchmark384.py","--all","--resume",*sys.argv[1:]],cwd=root,check=True)
