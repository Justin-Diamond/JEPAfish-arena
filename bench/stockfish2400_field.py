"""OpenBench schedule for Stockfish 19 (2400). The first match is the audited flagship test."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import classical_field as field
from four_ratings import ACTIVE, SUPER, LEWM, CONTROL, CLASSICAL, check_trial, pool_key
from dozen_arena import ROOT, digest, read_manifest, FIELD
from super_blind_field import capacity, archive_startup_failure

PLAYER = "Stockfish 19 (2400)"
OUT = ROOT/"runs/stockfish2400"
EXE = ".rivals/"+FIELD["Stockfish 19"]
OPTIONS = ["UCI_LimitStrength=true", "UCI_Elo=2400"]
SCHEDULE = sorted([v for v in ACTIVE if v not in (PLAYER, SUPER)],
                  key=lambda v:(v in (LEWM,field.GPU),v==LEWM,v))
assert len(set(SCHEDULE))==len(SCHEDULE)==25 and "Stockfish 16" not in SCHEDULE


def flags(opponent):
    return ["--base-engine", field.ENGINE] if opponent == CLASSICAL else field.flags(opponent)


def path(name):
    return OUT/("flagship.log" if name==SUPER else f"match-{SCHEDULE.index(name):02}.log")


def validate(name):
    log = path(name)
    if not log.exists(): return None
    lines = log.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[-1].startswith("{"): return None
    info = json.loads(lines[-1])
    test = info["id"]
    d = read_manifest(ROOT/f"runs/match-{test}.json")
    c,h = d["config"],d["sha256"]
    assert info == d["results"] and c["movetime"]==20 and c["seed"]==701
    assert c["book"]=="final50.txt" and h["book"]==digest("bench/final50.txt")
    assert d["openings"] == read_manifest(ROOT/"runs/match-632.json")["openings"]
    check_trial(d,sorted(d["openings"]))
    limited = "base" if name==SUPER else "dev"
    assert set(pool_key(d))=={name,PLAYER}
    assert c[limited+"_config"] == dict(Threads=1, Hash=16, UCI_LimitStrength=True, UCI_Elo=2400)
    assert c[limited+"_uci"]["name"]=="Stockfish 19" and h[limited]==digest(EXE)
    if name==SUPER:
        ref = read_manifest(ROOT/"runs/match-633.json")
        assert test==840 and h==ref["sha256"] and c["dev_mode"]=="super"
    else:
        args = flags(name)
        assert c["base_option"]==args[3::2] and c["base_engine"]==Path(args[1]).name
        assert h["base"]==digest(args[1])
        assert not c["base_config"].get("UCI_LimitStrength",False)
    return d


def completed():
    for name in [SUPER,*SCHEDULE]:
        t=validate(name)
        if t: yield t


def launch(opponent,limit):
    log = path(opponent)
    if not validate(opponent):
        archive_startup_failure(log)
        if log.exists(): raise RuntimeError(f"Check incomplete match in {log} before resuming")
        worker = "bench/run.py"
        env=dict(os.environ,OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1")
        if opponent==LEWM:
            worker="bench/lewm_field.py"
            env["JEPAFISH_LEWM_WORKER"]="1"
            limit=min(3,limit)
        for attempt in range(3):
            jobs=capacity(opponent,limit)
            cmd=[sys.executable,"-B","-u",worker,"--dev-engine",EXE,"--dev-label",PLAYER,
                 "--dev-option",OPTIONS[0],"--dev-option",OPTIONS[1],"--base-label",opponent,
                 *flags(opponent),"--book","bench/final50.txt","--seed","701","--games","100",
                 "--movetime","20","--hash","16","--jobs",str(jobs),
                 "--no-feed","--no-adjudication","--max-plies","300"]
            print("Starting",opponent,log.name,time.ctime(),flush=True)
            with log.open("x",encoding="utf-8") as stream:
                code=subprocess.call(cmd,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
            if not code: break
            if attempt==2 or not archive_startup_failure(log):
                raise RuntimeError(log.read_text(encoding="utf-8").splitlines()[-10:])
            time.sleep(25)
    d=validate(opponent)
    assert d
    test = d["results"]["id"]
    (OUT/"ready"/f"{test}.txt").write_text(str(test),encoding="ascii")
    print("Finished",test,opponent,d["results"]["wins"],d["results"]["draws"],d["results"]["losses"],flush=True)


if __name__=="__main__":
    if not __debug__: raise RuntimeError("Enable assertions to validate match inputs")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs",type=int,default=6,choices=range(1,11))
    parser.add_argument("--status",action="store_true")
    args=parser.parse_args()
    if not args.status:
        (OUT/"ready").mkdir(exist_ok=True,parents=True)
        assert validate(SUPER)
        for op in SCHEDULE:
            launch(op,args.jobs)
    print("Complete matches",len(list(completed())),flush=True)
