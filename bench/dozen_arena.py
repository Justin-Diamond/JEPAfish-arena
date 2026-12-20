"""Extend the existing million-game tournament with two 384 checkpoints. Keep all prior pairs."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

os.environ["JEPAFISH_STUDY"]="million"
from expanded import ROOT, FIELD, OPTIONS, GPU, LADDER, CONTROL, read_manifest

OUT=ROOT/"runs/dozen-arena"
CLASSIC="Classic JEPAfish"
SMALL="JEPAfish 384 (48k)"
BIG="JEPAfish 384 (1M)"
NAMES={"48k":SMALL,"1m":BIG}
MODELS={SMALL:"models/named/dozen384.nnue",BIG:"models/dozen-million/dozen.nnue"}
OPPONENTS=[CLASSIC,CONTROL,*LADDER,*FIELD]
ENGINE="engine/jepa-384.exe"

def digest(file):
    return sha256((ROOT/file).read_bytes()).hexdigest()

def check_weights(actor):
    path=ROOT/MODELS[actor]
    data=read_manifest(path.with_suffix(".json"))
    assert data["training_games"]==(48000 if actor==SMALL else 1000000)
    assert data["trainable_evaluator_parameters"]==148033
    assert path.stat().st_size==604452 and data["sha256"]==digest(path)
    assert not Path(str(path)+".pred").exists()
    return data

def path_for(tag,base):
    index=OPPONENTS.index(base) if base!=SMALL else len(OPPONENTS)
    return OUT/f"{tag}-{index:02}.log"

def rival(base):
    if base==SMALL:
        return ["--base-model",MODELS[SMALL],"--base-mode","tuned"]
    if base==CLASSIC:
        return ["--base-engine","release/JEPAfish-v1/JEPAfish-v1.exe","--base-option","Mode=foresight"]
    if base==CONTROL:
        return ["--base-engine","engine/jepa.exe","--base-option","Model=../models/million-baseline.nnue",
                "--base-option","Mode=tuned"]
    player="Stockfish 19" if base in LADDER else base
    args=["--base-engine",".rivals/"+FIELD[player]]
    for opt in (["UCI_LimitStrength=true","UCI_Elo="+str(LADDER[base])] if base in LADDER else OPTIONS.get(base,[])):
        args+=["--base-option",opt]
    return args

def checked(tag,base):
    path=path_for(tag,base)
    if not path.exists():return
    lines=path.read_text(encoding="utf8").splitlines()
    if not lines or not lines[-1].startswith("{"):return
    r=json.loads(lines[-1])
    m=read_manifest(ROOT/f"runs/match-{r['id']}.json")
    c,h=m["config"],m["sha256"]
    actor=NAMES[tag]
    assert m["results"]==r and not r["error"] and r["dev"]==actor and r["base"]==base
    assert r["games"]==c["games"]==100 and len(m["pairs"])==len(set(m["openings"]))==50
    assert r["tc"]==c["tc"]==c["base_tc"]=="MT=20" and c["hash"]==16 and c["seed"]==701
    assert c["max_plies"]==300 and c["no_adjudication"] and c["dev_mode"]=="tuned"
    assert h["dev"]==digest(MODELS[actor]) and h["engine"]==digest(ENGINE)
    assert h["book"]==digest("bench/final50.txt") and "dev_pred" not in h
    assert [p["opening"] for p in m["pairs"]]==m["openings"]
    expected=rival(base)
    if base==SMALL:
        assert h["base"]==digest(MODELS[base]) and c["base_mode"]=="tuned"
    else:
        assert h["base"]==digest(expected[1]) and c["base_option"]==expected[3::2]
        if base==CLASSIC:
            assert h["base_Model"]==digest("models/JEPAfish-v1.nnue")
            assert h["base_Model_pred"]==digest("models/JEPAfish-v1.nnue.pred")
        if base==CONTROL:
            assert h["base_Model"]==digest("models/million-baseline.nnue")
    return m

def run(tag,base,jobs):
    old=checked(tag,base)
    if old:
        print("Verified",old["results"]["id"],base,flush=True)
        return
    name=NAMES[tag]
    if base==GPU:jobs=1
    if base=="Smallbrain 7":jobs=min(6,jobs)
    cmd=[sys.executable,"-B","-u","bench/run.py","--engine",ENGINE,"--dev-model",MODELS[name],
        "--dev-mode","tuned","--dev-label",name,"--base-label",base,*rival(base),"--book","bench/final50.txt",
        "--games","100","--seed","701","--jobs",str(jobs),"--hash","16","--no-adjudication","--no-feed",
        "--max-plies","300","--movetime","20"]
    path=path_for(tag,base)
    print("Playing",name,base,flush=True)
    with path.open("x",encoding="utf8") as log:
        code=subprocess.call(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                env=dict(os.environ,OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1"))
    if code:raise RuntimeError(path.read_text(encoding="utf8").splitlines()[-6:])
    print(checked(tag,base)["results"],flush=True)

def pairs(tag):
    return ([SMALL] if tag=="1m" else [])+OPPONENTS

def completed():
    for tag in NAMES:
        for base in pairs(tag):
            trial=checked(tag,base)
            if trial:yield trial

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("tag",choices=(*NAMES,"gpu"))
    cli.add_argument("--jobs",type=int,default=10)
    cli.add_argument("--wait",action="store_true")
    args=cli.parse_args()
    OUT.mkdir(exist_ok=True)
    actor=NAMES.get(args.tag,BIG)
    if args.wait:
        while not (ROOT/MODELS[actor]).with_suffix(".json").is_file():
            time.sleep(3)
    check_weights(actor)
    if args.tag=="gpu":
        for tag in NAMES:run(tag,GPU,1)
    else:
        for base in pairs(args.tag):
            if base!=GPU:run(args.tag,base,args.jobs)
