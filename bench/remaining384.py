"""Coordinate pilots and GPU tournaments without sharing memory with a corpus trainer."""
import argparse
import ctypes
from pathlib import Path
import os
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/four-arena"

def run(log, *args):
    print(time.ctime(),log,args,flush=True)
    with (OUT/(log+".log")).open("a",encoding="utf8") as stdout, (OUT/(log+".err")).open("a",encoding="utf8") as stderr:
        ret=subprocess.call([sys.executable,"-B","-u",*args],cwd=ROOT,stdout=stdout,stderr=stderr)
    if ret:
        print(time.ctime(),log,"failed",ret,flush=True)
        return False
    print(time.ctime(),log,"finished",flush=True)
    return True

def wait(path):
    while not (ROOT/path).exists():time.sleep(6)
    time.sleep(8)

def inherited(pid,script,log,*flags):
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.restype=ctypes.c_void_p
    handle=kernel.OpenProcess(0x100000,False,pid)
    if handle:
        try:
            if kernel.WaitForSingleObject(ctypes.c_void_p(handle),0xffffffff)!=0:raise ctypes.WinError()
        finally:kernel.CloseHandle(ctypes.c_void_p(handle))
    assert run(log,script,"--watch",*flags)

def main(opts):
    if opts.stage=="judge":return inherited(opts.pid,"bench/four_judge.py","verification","--jobs","2")
    if opts.stage=="replays":return inherited(opts.pid,"bench/four_replays.py","packing")
    if opts.stage=="four":
        wait("models/blind-benchmark384-million/blind-benchmark.json")
        if run("panel","bench/controls384_quality.py","--four"):run("panel","bench/controls384_quality.py","--four","--check")
        return
    if opts.stage=="large":
        wait("models/large384-million/large.json")
        if run("large-panel","bench/large_quality.py"):run("large-panel","bench/large_quality.py","--check")
        return
    if opts.stage=="oracle":
        wait("models/oracle384/live.json")
        if run("oracle-parity","engine/oracle384.py","--verify-only"):
            if run("oracle-panel","bench/searchless384_quality.py","--multi"):
                run("oracle-panel","bench/searchless384_quality.py","--multi","--check")
            run("oracle-games","bench/search384_matches.py","multi","--jobs","2")
        return
    if opts.stage=="grid":
        wait("models/grid384/blind.json")
        if not run("grid-parity","engine/grid384.py","--verify-only","--net","models/grid384/named.jpc","models/grid384/blind.jpc"):
            return
        if run("grid-panel","bench/grid384_quality.py","--smoke") and run("grid-panel","bench/grid384_quality.py"):
            run("grid-panel","bench/grid384_quality.py","--check")
        if (ROOT/"bench/grid384_matches.py").exists():run("grid-games","bench/grid384_matches.py")
        return
    wait("models/blind-benchmark384-million/blind-benchmark.json")
    if not (ROOT/"models/oracle384/live.json").exists():
        if run("oracle-train","training/oracle384.py","--smoke"):
            run("oracle-train","training/oracle384.py","--cache",opts.cache)
    if not (ROOT/"models/oracle-benchmark384/live.json").exists():
        if run("oracle-control","training/oracle_benchmark.py","--smoke"):
            run("oracle-control","training/oracle_benchmark.py","--cache",opts.cache)
    if not (ROOT/"models/grid384/blind.json").exists():
        if run("grid-train","training/grid384.py","--smoke"):run("grid-train","training/grid384.py")
    if not (ROOT/"models/large384-million/large.json").exists():
        run("large-training","training/after_controls.py","--cache",opts.cache)
    run("gpu","bench/four_arena.py","gpu")
    if not (ROOT/"models/benchmark-large384-million/large.json").exists():
        run("large-control","training/large_benchmark384.py","--cache",opts.cache,"--resume")
    if (ROOT/"models/benchmark-large384-million/large.json").exists():
        if run("large-control","training/large_benchmark384.py","--check","--cache",opts.cache):
            run("large-control-match","bench/search384_matches.py","largebench","--jobs","6")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["judge","replays","four","large","grid","oracle","schedule"])
    parser.add_argument("--pid",type=int)
    parser.add_argument("--cache")
    main(parser.parse_args())
