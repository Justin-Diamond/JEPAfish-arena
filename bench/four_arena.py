"""One OpenBench schedule for four matched 384s and a larger evaluator against the locked 18-engine field."""
from itertools import combinations
import time
from dozen_arena import (ROOT, FIELD, LADDER, GPU, CLASSIC, CONTROL, SMALL, BIG, ENGINE, MODELS,
    digest, read_manifest, rival, checked, run, check_weights, pairs, json, argparse, os, sys, subprocess)

OUT=ROOT/"runs/four-arena"
LARGE="JEPAfish Large"
LARGE_ENGINE="engine/jepa-1040.exe"
NETS={BIG:MODELS[BIG],
      "Benchmark NNUE 384 (1M)":"models/benchmark384-million/benchmark.nnue",
      "Blind JEPAfish":"models/blind-jepa384-million/blind-jepa.nnue",
      "Blind Benchmark NNUE":"models/blind-benchmark384-million/blind-benchmark.nnue",
      LARGE:"models/large384-million/large.nnue"}
PLAYERS=list(NETS)
OLD=[CLASSIC,CONTROL,*FIELD]
CORE=PLAYERS[:-1]
SCHEDULE=list(combinations(CORE,2))+[(a,b) for a in CORE for b in OLD]
SCHEDULE+=[(a,LARGE) for a in CORE]+[(LARGE,b) for b in OLD]
assert len(set(SCHEDULE))==100
def logname(pair):
    return OUT/f"leg-{SCHEDULE.index(pair):02}.log"

def ready(name):
    path=ROOT/NETS[name]
    if not path.with_suffix(".json").exists():return False
    meta=read_manifest(path.with_suffix(".json"))
    assert meta["training_games"]==1000000 and meta["validation_games"]==2000
    assert meta["training_positions"]==54759348 and meta["trainable_evaluator_parameters"]==(400921 if name==LARGE else 148033)
    assert meta["sha256"]==digest(path) and path.stat().st_size==(4*(400921+8*1041) if name==LARGE else 604452)
    assert not path.with_suffix(".nnue.pred").exists()
    return True

def flags(side,name):
    if name not in NETS:
        assert side=="base"
        return rival(name)
    if name==LARGE and side=="base":
        return ["--base-engine",LARGE_ENGINE,"--base-option","Model=../"+NETS[name],"--base-option","Mode=tuned"]
    if name.startswith("Blind"):
        # External protocol suppresses the inert concept readout of blind models.
        return [f"--{side}-engine",ENGINE,f"--{side}-option","Model=../"+NETS[name],
                f"--{side}-option","Mode=tuned"]
    return [f"--{side}-model",NETS[name],f"--{side}-mode","tuned"]

def validate(pair):
    a,b=pair
    if a==BIG and b in OLD:return checked("1m",b)
    path=logname(pair)
    if not path.exists():return
    lines=path.read_text(encoding="utf8").splitlines()
    if not lines or not lines[-1].startswith("{") or not lines[-1].endswith("}"):return
    r=json.loads(lines[-1])
    t=read_manifest(ROOT/f"runs/match-{r['id']}.json")
    c,h=t["config"],t["sha256"]
    assert t["results"]==r and (r["dev"],r["base"])==pair and r["games"]==100 and not r["error"]
    assert c["hash"]==16 and c["no_adjudication"] and c["max_plies"]==300
    assert r["tc"]==c["tc"]==c["base_tc"]=="MT=20" and c["seed"]==701
    assert len(t["pairs"])==len(set(t["openings"]))==50 and h["book"]==digest("bench/final50.txt")
    for side,name in (("dev",a),("base",b)):
        args=flags(side,name)
        if args[0].endswith("-engine"):
            assert c[side+"_option"]==args[3::2] and h[side]==digest(args[1])
            if name in NETS:assert h[side+"_Model"]==digest(NETS[name])
            if name==CLASSIC:
                assert h[side+"_Model"]==digest("models/JEPAfish-v1.nnue")
                assert h[side+"_Model_pred"]==digest("models/JEPAfish-v1.nnue.pred")
            if name==CONTROL:assert h[side+"_Model"]==digest("models/million-baseline.nnue")
        else:
            assert c[side+"_mode"]=="tuned" and h["engine"]==digest(LARGE_ENGINE if name==LARGE else ENGINE)
            assert h[side]==digest(NETS[name]) and side+"_pred" not in h
    return t

def completed():
    for pair in SCHEDULE:
        trial=validate(pair)
        if trial:yield trial

def launch(pair,jobs):
    a,b=pair
    if a==BIG and b in OLD:
        run("1m",b,jobs)
        return
    if validate(pair):return
    if b=="Smallbrain 7":jobs=min(jobs,6)
    if b==GPU:jobs=1
    assert ready(a) and (b not in NETS or ready(b))
    cmd=[sys.executable,"-B","-u","bench/run.py","--engine",LARGE_ENGINE if a==LARGE else ENGINE,"--dev-label",a,"--base-label",b,
         *flags("dev",a),*flags("base",b),"--book","bench/final50.txt","--games","100","--hash","16",
         "--max-plies","300","--no-adjudication","--no-feed","--seed","701","--movetime","20","--jobs",str(jobs)]
    print("Playing",a,b,flush=True)
    path=logname(pair)
    with path.open("x",encoding="utf8") as log:
        status=subprocess.call(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,
                        OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1"))
    if status:raise RuntimeError(path.read_text(encoding="utf8").splitlines()[-8:])
    print(validate(pair)["results"],flush=True)

def wait_for(name):
    while not ready(name):
        time.sleep(5)
    print("Verified weights",name,flush=True)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=("cpu","gpu","status","large"))
    cli.add_argument("--jobs",type=int,default=12)
    opts=cli.parse_args()
    OUT.mkdir(exist_ok=True)
    if opts.stage=="status":
        rows=list(completed())
        print("Complete",len(rows),"of",len(SCHEDULE))
        return
    if opts.stage=="large":
        wait_for(LARGE)
        for pair in SCHEDULE:
            if LARGE in pair:launch(pair,opts.jobs)
        print("Large schedule complete.",flush=True)
        return
    if opts.stage=="gpu":
        wait_for(CORE[-1])
        for name in CORE:launch((name,GPU),1)
        run("48k",GPU,1)
        return
    wait_for(BIG)
    check_weights(BIG)
    run("1m",SMALL,opts.jobs)
    for level in (CLASSIC,CONTROL,*LADDER):run("1m",level,opts.jobs)
    pending=[pair for pair in SCHEDULE if LARGE not in pair and pair[1]!=GPU and not validate(pair)]
    while pending:
        available={name for name in PLAYERS if ready(name)}
        pair=next((p for p in pending if all(name not in NETS or name in available for name in p)),None)
        if pair is None:
            time.sleep(5)
            continue
        launch(pair,opts.jobs)
        pending.remove(pair)
    print("All four CPU schedules complete.",flush=True)

if __name__=="__main__":main()
