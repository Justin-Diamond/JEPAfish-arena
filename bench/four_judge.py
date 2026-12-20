"""Audit completed PGNs and run the locked championship ACPL procedure as the schedule advances."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/four-arena/judge"
ENV=dict(os.environ,OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",PYTHONUTF8="1")
def finished():
    seen=set()
    for directory,pattern in [("dozen-arena","[14]*-??.log"),("four-arena","leg-??.log")]:
        for log in (ROOT/"runs"/directory).glob(pattern):
            try:r=json.loads(log.read_text(encoding="utf8").strip().splitlines()[-1])
            except (PermissionError,IndexError,json.JSONDecodeError):continue
            assert r["games"]==100 and not r["error"] and r["id"] not in seen
            seen.add(r["id"])
    return seen

def one(i,jobs):
    stamp=OUT/f"{i}.verified"
    if stamp.exists():return
    print("Checking",i,flush=True)
    for attempt in range(4):
        audit=subprocess.run([sys.executable,"-B","bench/audit.py",str(i)],cwd=ROOT,env=ENV,
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if audit.returncode==0:break
        if attempt==3:raise RuntimeError(audit.stdout)
        time.sleep(4)
    assert f"#{i} verified 100 legal games".encode() in audit.stdout
    # A reader can hold the summary during atomic replacement on Windows.
    # Resume from the existing checkpoint only for a transient sharing error.
    path=OUT/f"{i}.log"
    for attempt in range(4):
        with path.open("a",encoding="utf8") as log:
            job=subprocess.run([sys.executable,"-B","bench/acpl.py",str(i),"--nodes","12000",
                "--jobs",str(jobs),"--out",str(OUT)],cwd=ROOT,env=ENV,stdout=log,stderr=subprocess.STDOUT)
        if job.returncode==0:break
        last=path.read_text(encoding="utf8",errors="replace").strip().splitlines()
        if attempt==3 or not last or not last[-1].startswith(("PermissionError: [WinError 5]", "PermissionError: [WinError 32]")):
            job.check_returncode()
        time.sleep(2**attempt)
    data=json.loads((OUT/f"{i}.json").read_bytes())
    assert data["complete"] and len(data["records"])==100
    stamp.write_bytes(audit.stdout)
    print("Completed",i,data["dev"]["acpl"],data["base"]["acpl"],flush=True)

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--watch",action="store_true")
    cli.add_argument("--jobs",type=int,default=2)
    args=cli.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    while True:
        tests=finished()
        for i in sorted(tests):one(i,args.jobs)
        if not args.watch or len(tests)==127:return
        time.sleep(8)

if __name__=="__main__": main()
