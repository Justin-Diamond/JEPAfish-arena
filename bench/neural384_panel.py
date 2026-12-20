"""48k neural-only static score on the locked 500-board panel. No games or training.

Use --build-only to stage the diagnostic UCI engine. Run with no arguments
to collect moves, or --check to recheck scores, hashes and bootstrap offline.
"""
import argparse
from contextlib import ExitStack
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[variable] = "1"
import chess.engine
import numpy as np
from presearch_quality import (ROOT, SEED, BOOT, COUNT, CAP, BUDGET, JUDGE_NODES, OPTIONS,
                               STOCKFISH, hash_file, loss, evaluate)
from classical_panel import DEST as RULES, PANEL, FIXED
sys.path.insert(0,str(ROOT/"engine"))
import super384

OUT = RULES.with_name("neural-panel.json")
PILOT = ROOT/"models/super384/pilot48.nnue"
PRED = PILOT.with_suffix(".nnue.pred")
EXE = ROOT/"engine/super-neural48.exe"
ARMS = {"blend": FIXED, "neural": EXE}
FLAGS = getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)


def low_priority():
    if os.name == "nt":
        api = ctypes.windll.kernel32
        api.GetCurrentProcess.restype = ctypes.c_void_p
        proc = ctypes.c_void_p(api.GetCurrentProcess())
        if not api.SetPriorityClass(proc,FLAGS):
            raise ctypes.WinError()
        # Inherit one available logical CPU through the compiler and UCI children.
        p, system = ctypes.c_size_t(), ctypes.c_size_t()
        if not api.GetProcessAffinityMask(proc,ctypes.byref(p),ctypes.byref(system)):
            raise ctypes.WinError()
        if not api.SetProcessAffinityMask(proc,ctypes.c_size_t(p.value & -p.value)):
            raise ctypes.WinError()
    else:
        os.nice(10)
        if hasattr(os,"sched_setaffinity"):
            os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})


def build(tmp):
    # Capture the compiler call after Super has generated the fixed and live
    # branches. Remove only the 50/50 blend in this temporary source.
    with patch.object(super384,"subprocess") as capture:
        exe=super384.build(tmp)
        command=capture.run.call_args.args[0]
    path=tmp/"search.hpp"
    src=path.read_bytes()
    old=b"cp=(cp+(stm?-1:1)*acc[ply].positional[board.occ().count()<14])/2;"
    new=b"cp=neural; // Neural-only diagnostic."
    assert src.count(old)==1 and new not in src
    patched=src.replace(old,new)
    assert patched.replace(new,old)==src
    start=patched.index(b"#ifdef JEPA_NAMED",patched.index(b"if(tuned() && !atFrontier())"))
    end=patched.index(b"\n        }",start)
    assert b'blendCp' in patched[start:end]
    path.write_bytes(patched[:start]+br'''            out<<",\"neuralCp\":"<<sign*acc[0].score(stm)
               <<",\"neuralOnlyCp\":"<<sign*evaluate(0);'''+patched[end:])
    main=tmp/"main.cpp"
    src_main=main.read_bytes()
    assert src_main.count(b"id name JEPAfish Super 384")==1
    main.write_bytes(src_main.replace(b"id name JEPAfish Super 384",b"id name Super JEPAfish"))
    subprocess.run(command,cwd=tmp,check=True,creationflags=FLAGS)
    return exe,dict(originalSearch=hashlib.sha256(src).hexdigest(),patchedSearch=hash_file(path),
                    executable=hash_file(exe),removed=old.decode(),replacement=new.decode())


def pilot():
    source=ROOT/"models/named/dozen384.nnue"
    meta=json.loads(source.with_suffix(".json").read_bytes())
    assert meta["training_games"]==48000 and meta["horizon"]==4
    assert hash_file(source)==meta["sha256"]==hash_file(PILOT)
    assert hash_file(source.with_suffix(".predictor"))==meta["predictor_sha256"]==hash_file(PRED)


def stage():
    pilot()
    if EXE.exists():
        raise FileExistsError(EXE)
    with tempfile.TemporaryDirectory(prefix="super-neural48-") as d:
        exe,meta=build(Path(d))
        with chess.engine.SimpleEngine.popen_uci(str(exe),timeout=120,creationflags=FLAGS) as e:
            assert e.id["name"]=="Super JEPAfish"
            e.configure({"Threads":1,"Hash":16,"Model":str(PILOT),"Mode":"super"})
            for fen in super384.CASES:
                b=chess.Board(fen)
                r=e.play(b,chess.engine.Limit(nodes=8000),game=object(),info=chess.engine.INFO_ALL)
                data=json.loads(r.info["string"].removeprefix("jepa "))
                assert r.move in b.legal_moves and data["mode"]=="super" and data["predictions"]==1
                assert data["neuralCp"]==data["neuralOnlyCp"] and data["windowCp"] in (20,40,60)
                assert "blendCp" not in data and "rulesCp" not in data
            e.quit()
        shutil.copyfile(exe,EXE)
        print(EXE,meta,flush=True)


def load():
    pilot()
    rules,quality=(json.loads(f.read_bytes()) for f in (RULES,PANEL))
    assert len(rules["boards"])==len(quality["boards"])==COUNT==500
    assert len({b["source"] for b in quality["boards"]})==COUNT
    assert quality["budget"]==BUDGET==16000 and quality["judgeNodes"]==JUDGE_NODES==60000
    assert BOOT==5000 and SEED==1303 and CAP==1000
    assert all(rules["hashes"][f.name]==hash_file(f) for f in (FIXED,PANEL,STOCKFISH))
    assert quality["hashes"]["engine/super384.py"]==hash_file(super384.HERE/"super384.py")
    files=[RULES,PANEL,EXE,FIXED,PILOT,PRED,STOCKFISH,Path(__file__).resolve(),
           ROOT/"bench/acpl.py",ROOT/"bench/single_quality.py",ROOT/"models/named/dozen384.json"]
    files.extend(super384.HERE/n for n in ["super384.py","main.cpp","nnue.hpp","vendor/chess.hpp","search.hpp","project.hpp"])
    # Reuse only positions and Stockfish judgments. Both decisions are fresh.
    refs=[]
    for old,q in zip(rules["boards"],quality["boards"],strict=True):
        assert old["fen"]==q["fen"] and old["best"]==q["best"]
        refs.append(dict(source=q["source"],ply=q["ply"],fen=old["fen"],best=old["best"],judge=old["judge"]))
    return refs,{f.relative_to(ROOT).as_posix():hash_file(f) for f in files}


def measure(refs):
    rows=[]
    with ExitStack() as stack:
        def launch(binary,settings):
            p=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(binary),cwd=str(binary.parent),
                                      timeout=180,creationflags=FLAGS))
            p.configure(settings)
            return p
        sf=launch(STOCKFISH,OPTIONS)
        assert sf.id["name"]=="Stockfish 19"
        settings={"Threads":1,"Hash":16,"Model":str(PILOT),"Mode":"super"}
        engines={k:launch(exe,settings) for k,exe in ARMS.items()}
        assert engines["neural"].id["name"]=="Super JEPAfish"
        for i,old in enumerate(refs):
            b=chess.Board(old["fen"])
            row={**old,"judge":dict(old["judge"]),"players":{}}
            for key in (list(ARMS) if i%2==0 else list(reversed(ARMS))):
                result=engines[key].play(b,chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
                info=result.info
                data=json.loads(info["string"].removeprefix("jepa "))
                player={field:data[field] for field in ("mode","predictions","windowCp","attempts","retries","driftMse","horizon")}
                if key=="blend":
                    player["blendCp"]=data["blendCp"]
                else:
                    assert "blendCp" not in data and "rulesCp" not in data
                    player.update(neuralCp=data["neuralCp"],neuralOnlyCp=data["neuralOnlyCp"])
                row["players"][key]=dict(**player,nodes=info["nodes"],depth=info["depth"],move=result.move.uci())
            for m in sorted({p["move"] for p in row["players"].values()}-row["judge"].keys()):
                row["judge"][m]=evaluate(sf,b,JUDGE_NODES,b.parse_uci(m))
            for p in row["players"].values():
                p.update(loss(row,p["move"]))
            audit(row,old)
            rows.append(row)
            if i==0 or (i+1)%50==0:
                print(i+1,"positions",flush=True)
    return rows


def audit(row,old):
    assert all(row[k]==old[k] for k in ("source","fen","ply","best"))
    assert all(row["judge"][k]==v for k,v in old["judge"].items())
    assert set(row["judge"])==set(old["judge"])|{p["move"] for p in row["players"].values()}
    assert set(row["players"])==set(ARMS)
    b=chess.Board(row["fen"])
    hybrid,neural=(row["players"][k] for k in ARMS)
    cp,rules,total=hybrid["blendCp"]
    assert total==int((cp+rules)/2)
    assert cp==neural["neuralCp"]==neural["neuralOnlyCp"]
    assert "blendCp" not in neural and "rulesCp" not in neural
    assert hybrid["windowCp"]==neural["windowCp"] and hybrid["driftMse"]==neural["driftMse"]
    for p in row["players"].values():
        assert p["mode"]=="super" and p["predictions"]==1 and p["horizon"]==4
        assert 0<=p["retries"]<=p["attempts"]
        assert 0<p["nodes"]<=BUDGET and p["depth"]>0 and b.parse_uci(p["move"]) in b.legal_moves
        assert p["windowCp"]==(20 if p["driftMse"]<=.0008 else 60 if p["driftMse"]>=.0028 else 40)
        assert all(v==p[k] for k,v in loss(row,p["move"]).items())
        assert row["judge"][p["move"]]["move"]==p["move"]


def summarize(rows,refs):
    draws=np.random.default_rng(SEED).integers(COUNT,size=(BOOT,COUNT))
    def ci(a):
        return np.quantile(a[draws].mean(axis=1),[.025,.975]).round(5).tolist()
    def arr(name,key):
        return np.array([r["players"][name][key] for r in rows])
    means={}
    for k in ARMS:
        v=arr(k,"loss_cp")
        means[k]=dict(acpl=float(v.mean()),acpl95=ci(v),best=round(100*float(arr(k,"match").mean()),4),
                      depth=float(arr(k,"depth").mean()),nodes=float(arr(k,"nodes").mean()),
                      attempts=float(arr(k,"attempts").mean()),retries=float(arr(k,"retries").mean()))
    d=arr("neural","loss_cp")-arr("blend","loss_cp")
    depth=arr("neural","depth")-arr("blend","depth")
    comparison=dict(delta=float(d.mean()),delta95=ci(d),changed=int(sum(arr("neural","move")!=arr("blend","move"))),
                    better=int(sum(d<0)),worse=int(sum(d>0)),depthDelta=float(depth.mean()),depthDelta95=ci(depth))
    added=sum(len(r["judge"])-len(old["judge"]) for r,old in zip(rows,refs,strict=True))
    return dict(means=means,neuralVsBlend=comparison,newJudgeSearches=added)


def main(check):
    refs,hashes=load()
    if check:
        data=json.loads(OUT.read_bytes())
        assert data["hashes"]==hashes
        rows=data["boards"]
        for r,old in zip(rows,refs,strict=True):
            audit(r,old)
        summary=summarize(rows,refs)
        assert all(data[k]==v for k,v in summary.items())
    else:
        if OUT.exists():
            raise FileExistsError(f"Use --check for the saved result at {OUT}")
        rows=measure(refs)
        assert all(hash_file(ROOT/k)==v for k,v in hashes.items())
        summary=summarize(rows,refs)
        data=dict(hashes=hashes,positions=COUNT,budget=BUDGET,judgeNodes=JUDGE_NODES,
                  judge="Stockfish 19",judgeOptions=OPTIONS,cap=CAP,threads=1,jobs=1,playerHashMB=16,
                  trainingGames=48000,models={k:v.relative_to(ROOT).as_posix() for k,v in ARMS.items()},
                  weights=PILOT.relative_to(ROOT).as_posix(),horizon=4,mode="super",
                  bootstrap=dict(seed=SEED,draws=BOOT,confidence=.95,unit="paired source game"),
                  method="Unrated diagnostic with two fresh cold searches and identical 48k weights. Both use live aspiration windows. "
                         "Only the static score changes. White scores and identical root drift checked on each board. "
                         "Stockfish 19 forced-move judgments reused when present. Loss follows the original panel. "
                         "neuralVsBlend is neural-only minus the original 50/50 blend. Positive ACPL deltas are worse. "
                         "Intervals omit training-seed uncertainty. No retraining or inference-speed estimate.",
                  **summary,boards=rows)
        OUT.write_text(json.dumps(data,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group()
    group.add_argument("--check",action="store_true")
    group.add_argument("--build-only",action="store_true")
    args=cli.parse_args()
    if not __debug__:
        raise RuntimeError("Assertions required")
    low_priority()
    if args.build_only:
        stage()
    else:
        main(args.check)
