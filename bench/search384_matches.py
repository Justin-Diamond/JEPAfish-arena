"""Independent OpenBench pilot for one-call JEPA, Classic-style and reply-free play."""
import argparse, json, sys, subprocess, time
from pathlib import Path
from statistics import mean
from openbench_local import ROOT, digest
from run import RUNS, options, schedule, snapshot

HERE=RUNS/"super384"
NET="models/dozen-million/dozen.nnue"
BENCH="models/benchmark384-million/benchmark.nnue"
LIVE="models/super384/live.nnue"
MULTI="models/oracle384/live.nnue"
ORACLE_BENCH="models/oracle-benchmark384/live.nnue"
LARGE="models/large384-million/large.nnue"
LARGE_BENCH="models/benchmark-large384-million/large.nnue"
LABEL={"oracle":"Four-ply Oracle","multioracle":"Oracle JEPAfish","super":"Super JEPAfish","fixed":"Fixed window","tuned":"JEPAfish",
       "classic4":"JEPAfish four-ply correction","greedy":"Searchless JEPAfish",
       "baseline":"Searchless Benchmark NNUE","random":"Random legal","gpt":"ChessDux","sf":"Stockfish 19 (1320)"}
ORDER=[(a,b,tc) for tc in ("time","nodes") for a,b in [("super","tuned"),("super","fixed"),("classic4","tuned")]]
GREEDY=[("greedy",b,"time") for b in ("baseline","random","tuned","sf","gpt")]
GREEDY.insert(0,("oracle","greedy","time"))
MULTIPLE=[("multioracle",b,"time") for b in ("greedy","oracle","tuned","sf","gpt")]
CASES={"-".join(k):k for k in ORDER+GREEDY+MULTIPLE}
LABEL.update(large="JEPAfish Large",largebench="Benchmark NNUE Large",superbench="Super Benchmark NNUE",
             oraclebench="Oracle Benchmark NNUE")
CASES.update(superbench=("super","superbench","time"),oraclebench=("multioracle","oraclebench","time"),
             largebench=("large","largebench","time"))
LABEL.update(super48="Super JEPAfish (48k)",blind48="Blind JEPAfish (48k)")
LABEL.update(neural48="Neural JEPAfish (48k)")
LABEL.update(neural1m="Neural JEPAfish (1M)")
LABEL.update(regular201="Classic Benchmark NNUE")
CASES["neural1m-regular201-nodes"]=("neural1m","regular201","nodes")
CASES.update({f"neural1m-{b}-nodes":("neural1m",b,"nodes") for b in ("super","superbench")})
CASES.update({f"neural48-super48-{tc}":("neural48","super48",tc) for tc in ("time","nodes")})
CASES.update({f"super48-blind48-{tc}":("super48","blind48",tc) for tc in ("time","nodes")})
PILOT_LIVE=Path("models/super384/pilot48.nnue")
PILOT_BLIND=Path("models/named/unlabeled384.nnue")

def pilot_inputs():
    """The 48k weights of test 502, with its own four-ply head reattached."""
    source=Path("models/named/dozen384.nnue")
    a,b=[json.loads(path.with_suffix(".json").read_bytes()) for path in (source,PILOT_BLIND)]
    assert a["training_games"]==b["training_games"]==48000
    for field in ("initial_sha256","training_positions","epochs","mask_fraction","horizon","seed","batch","temporal_weight"):
        assert a[field]==b[field]
    assert a["sha256"]==digest(source) and b["sha256"]==digest(PILOT_BLIND)
    assert a["predictor_sha256"]==digest(source.with_suffix(".predictor"))
    for src,dst in ((source,PILOT_LIVE),(source.with_suffix(".predictor"),Path(str(PILOT_LIVE)+".pred"))):
        if not dst.exists():
            with dst.open("xb") as stream:stream.write(src.read_bytes())
        assert digest(src)==digest(dst)

def config(key,jobs):
    a,b,tc=CASES[key]
    if a=="neural48":
        pilot_inputs()
        return ["--games","200","--jobs",str(jobs),"--book","bench/target400.txt","--hash","16","--seed","6512",
                "--no-feed","--no-adjudication","--max-plies","300","--dev-label",LABEL[a],"--base-label",LABEL[b],
                "--engine","engine/super384.exe","--dev-native","engine/super-neural48.exe",
                "--dev-model",str(PILOT_LIVE),"--base-model",str(PILOT_LIVE),"--dev-mode","super","--base-mode","super"
                ] + (["--movetime","26"] if tc=="time" else ["--nodes","8000"])
    if a=="super48":
        pilot_inputs()
        return ["--games","200","--jobs",str(jobs),"--book","bench/target400.txt","--hash","16","--seed","6512",
                "--no-feed","--no-adjudication","--max-plies","300","--dev-label",LABEL[a],"--base-label",LABEL[b],
                "--engine","engine/super384.exe","--dev-model",str(PILOT_LIVE),"--base-model",str(PILOT_BLIND),
                "--dev-mode","super","--base-mode","tuned"] + (["--movetime","26"] if tc=="time" else ["--nodes","8000"])
    args=["--games","100","--jobs",str(jobs),"--book","bench/final50.txt","--hash","16","--seed","701",
          "--no-feed","--no-adjudication","--max-plies","300","--dev-label",LABEL[a],"--base-label",LABEL[b]]
    args+=["--movetime","20"] if tc=="time" else ["--nodes","8000"]
    if a=="neural1m":
        assert Path(LIVE).read_bytes()==Path(NET).read_bytes()
        assert Path(LIVE+".pred").read_bytes()==Path(NET).with_suffix(".predictor").read_bytes()
        assert json.loads(Path(NET).with_suffix(".json").read_bytes())["training_games"]==1000000
        if b=="regular201":
            return args+["--engine","engine/super384.exe","--dev-native","engine/super-neural48.exe",
                         "--dev-model",LIVE,"--dev-mode","super","--base-engine","engine/jepa.exe",
                         "--base-option","Model=../models/million-baseline.nnue","--base-option","Mode=tuned"]
        return args+["--engine","engine/super384.exe","--dev-native","engine/super-neural48.exe",
                     "--dev-model",LIVE,"--dev-mode","super","--base-model",LIVE if b=="super" else BENCH,
                     "--base-mode","super" if b=="super" else "fixed"]
    if key in {"superbench","oraclebench","largebench"}:
        engine,dev,base,ma,mb={
            "superbench":("super384",LIVE,BENCH,"super","fixed"),
            "oraclebench":("oracle384",MULTI,ORACLE_BENCH,"multioracle","multioracle"),
            "largebench":("jepa-1040",LARGE,LARGE_BENCH,"tuned","tuned")
        }[key]
        return args+["--engine",f"engine/{engine}.exe","--dev-model",dev,"--base-model",base,"--dev-mode",ma,"--base-mode",mb]
    if a not in ("greedy","oracle","multioracle"):
        assert Path(LIVE).read_bytes()==Path(NET).read_bytes()
        assert Path(LIVE+".pred").read_bytes()==Path("models/dozen-million/dozen.predictor").read_bytes()
        return args+["--engine","engine/super384.exe","--dev-model",LIVE,"--base-model",LIVE,"--dev-mode",a,"--base-mode",b]
    model={"greedy":NET,"oracle":LIVE,"multioracle":MULTI}[a]
    args+=["--engine","engine/oracle384.exe" if a=="multioracle" else "engine/searchless384.exe","--dev-model",model,"--dev-mode",a]
    if b=="greedy":args+=["--base-model",NET,"--base-mode","greedy"]
    if b=="oracle":args+=["--base-model",LIVE,"--base-mode","oracle"]
    field=json.loads((ROOT/"bench/field.json").read_bytes())
    if b=="baseline":args+=["--base-model",BENCH,"--base-mode","greedy"]
    if b=="tuned":args+=["--base-engine","engine/jepa-384.exe","--base-option","Model=../"+NET,"--base-option","Mode=tuned"]
    if b=="random":args+=["--base-engine","engine/random_control.exe"]
    if b=="gpt":args+=["--base-engine",".rivals/"+field["ChessDux"]["exe"]]
    if b=="sf":args+=["--base-engine",".rivals/"+field["Stockfish 19"]["exe"],"--base-option","UCI_LimitStrength=true","--base-option","UCI_Elo=1320"]
    return args

def process(key,jobs,check):
    log=HERE/(key+".log")
    args=config(key,jobs)
    parsed=options(args)
    if not log.exists():
        assert not check
        print(time.ctime(),"Playing",key,flush=True)
        with log.open("x",encoding="utf8") as handle:
            subprocess.run([sys.executable,"-B","-u","bench/run.py",*args],cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT,check=True)
    r=json.loads(log.read_text(encoding="utf8").splitlines()[-1])
    i=r["id"]
    m=json.loads((RUNS/f"match-{i}.json").read_bytes())
    conf=m["config"]
    n_games=parsed.games
    assert r==m["results"] and r["games"]==n_games and not r["error"] and r["tc"]==parsed.tc
    assert all(conf[f]==getattr(parsed,f) for f in ["dev_mode","base_mode","hash","no_adjudication","max_plies","seed","dev_label","base_label"])
    assert m["openings"]==[n for n,b in schedule(parsed)] and len(m["pairs"])==n_games//2
    h=m["sha256"]
    assert h["engine"]==digest(parsed.engine) and h["book"]==digest(parsed.book)
    pilot=CASES[key][0]=="super48"
    neural=CASES[key][0]=="neural48"
    neural1m=CASES[key][0]=="neural1m"
    assert h["dev"]==digest(PILOT_LIVE if pilot or neural else Path(LARGE if key=="largebench" else NET))
    if neural1m:
        assert h["dev_native"]==digest(parsed.dev_native) and h["dev_native"]!=h["engine"]
        assert h["dev_pred"]==digest(Path(LIVE+".pred"))
        if parsed.base_engine:
            assert h["base"]==digest(parsed.base_engine)
            assert h["base_Model"]==digest(Path("models/million-baseline.nnue"))
            assert h["base_Model"]==json.loads((RUNS/"match-632.json").read_bytes())["sha256"]["base_Model"]
        elif parsed.base_mode=="super":
            assert h["base_pred"]==h["dev_pred"] and h["base"]==h["dev"]
        else:
            assert "base_pred" not in h and h["base"]==digest(Path(BENCH))
        assert json.loads((RUNS/"match-573.json").read_bytes())["openings"]==m["openings"]
    elif neural:
        assert h["dev_native"]==digest(parsed.dev_native) and h["dev_native"]!=h["engine"]
        assert h["dev"]==h["base"] and h["dev_pred"]==h["base_pred"]==digest(Path(str(PILOT_LIVE)+".pred"))
        assert json.loads((RUNS/"match-502.json").read_bytes())["openings"]==m["openings"]
    elif pilot:
        previous=json.loads((RUNS/"match-502.json").read_bytes())
        assert previous["openings"]==m["openings"]
        assert h["dev"]==previous["sha256"]["dev"]
        assert h["base"]==digest(PILOT_BLIND)==previous["sha256"]["base_Model"]
        assert h["dev_pred"]==digest(Path(str(PILOT_LIVE)+".pred")) and "base_pred" not in h
    elif key in {"superbench","oraclebench","largebench"}:
        assert h["base"]==digest(Path(LARGE_BENCH if key=="largebench" else BENCH))
        for side in ("dev","base"):
            if key=="oraclebench" or (key=="superbench" and side=="dev"):
                assert h[side+"_pred"]==digest(Path(str(getattr(parsed,side+"_model"))+".pred"))
            else:assert side+"_pred" not in h
    elif parsed.dev_mode not in ("greedy","oracle","multioracle"):
        assert h["dev"]==h["base"] and h["dev_pred"]==h["base_pred"]==digest(Path(LIVE+".pred"))
    else:
        if parsed.dev_mode!="greedy":assert h["dev_pred"]==digest(Path(str(parsed.dev_model)+".pred"))
        if parsed.base_model:
            assert h["base"]==digest(parsed.base_model)
            if parsed.base_mode=="oracle":assert h["base_pred"]==digest(Path(LIVE+".pred"))
        else:assert h["base"]==digest(parsed.base_engine)
    path=HERE/(key+".verified")
    if not check:
        for n in range(6):
            result=subprocess.run([sys.executable,"-B","bench/audit.py",str(i)],cwd=ROOT,capture_output=True)
            if result.returncode==0:
                audit=result.stdout
                break
            if b"Still processing" not in result.stderr or n==5:raise RuntimeError(result.stderr)
            time.sleep(4)
        assert f"#{i} verified {n_games} legal games".encode() in audit
        path.write_bytes(audit)
    assert path.read_text().startswith(f"#{i} verified {n_games} legal games")
    stats=[[],[]]
    for game in range(1,n_games+1):
        item=json.loads((RUNS/f"replays/{i}-{game}.json").read_bytes())
        for ply,frame in enumerate(item["frames"][:-1]):
            v=frame["engines"][ply%2]
            if not v:continue
            assert v["ply"]==ply
            if (neural or neural1m) and v["mode"]!="external":
                assert v["predictions"]==int(v["mode"]=="super")
                assert v.get("horizon")== (4 if v["mode"]=="super" else None)
                if (ply+game-1)%2==0:
                    assert "blendCp" not in v and v["neuralCp"]==v["neuralOnlyCp"]
                else:
                    assert "blendCp" in v and "neuralOnlyCp" not in v
            stats[(ply+game-1)%2].append(v)
    data=dict(r,scorePct=100*(r["wins"]+.5*r["draws"])/n_games)
    for side,values in zip(("dev","base"),stats):
        assert all(v["mode"]==conf[side+"_mode"] for v in values)
        if pilot:assert all(v["predictions"]==int(side=="dev") for v in values)
        ms=sum(p[side+"_wall_ns"] for p in m["pairs"])/1e6/len(values)
        summary=dict(moves=len(values),ms=round(ms,5))
        for f in ("depth","nodes","predictions","attempts","retries","candidates"):
            if all(f in v for v in values):summary[f]=round(mean(v[f] for v in values),4)
        data[side+"Stats"]=summary
    out=HERE/(key+".json")
    if check:assert json.loads(out.read_bytes())==data
    else:snapshot(out,data)
    print(data,flush=True)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cases",nargs="+")
    cli.add_argument("--jobs",type=int,default=3)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    HERE.mkdir(exist_ok=True)
    for key in args.cases:
        for k in (["-".join(t) for t in dict(super=ORDER,greedy=GREEDY,multi=MULTIPLE)[key]] if key in {"super","greedy","multi"} else [key]):
            process(k,args.jobs,args.check)
