"""Keep the large run sequential so only one full corpus occupies RAM."""
import json
from pathlib import Path
import sys
import subprocess
import time

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    meta=root/"models/blind-benchmark384-million/blind-benchmark.json"
    deadline=time.monotonic()+7200
    while not meta.is_file():
        if time.monotonic()>deadline:raise TimeoutError(meta)
        time.sleep(5)
    time.sleep(5)
    assert json.loads(meta.read_bytes())["training_games"]==1000000
    subprocess.run([sys.executable,"-B","-u","training/large384.py","--resume",*sys.argv[1:]],cwd=root,check=True)
