"""Isolated four-ply JEPA aspiration experiment on the million-game 384.

Build and verify with python engine/super384.py. Use --verify-only to retest
without writing any files or --calibrate to reproduce training-set thresholds.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
from test_engine import CASES, HERE, chess, embed, forecast, np, unpack
from test_policy import run
from protect384 import change

ROOT = HERE.parent
EXE = HERE/"super384.exe"
BASE = HERE/"jepa-384.exe"
REF = ROOT/"models/dozen-million/dozen.nnue"
NET = ROOT/"models/super384/live.nnue"
PRED = NET.with_suffix(".nnue.pred")
SHAPES = [(768,192),(192,),(9,384),(9,)]
HEAD = [(64,384),(64,),(384,64),(384,)]


def weights(copy=False):
    meta = json.loads(REF.with_suffix(".json").read_bytes())
    assert meta["training_games"] == 1000000 and meta["horizon"] == 4
    for f,dest,key,n in ((REF,NET,"sha256",151113),
                         (REF.with_suffix(".predictor"),PRED,"predictor_sha256",49600)):
        assert f.stat().st_size == 4*n
        assert hashlib.sha256(f.read_bytes()).hexdigest() == meta[key]
        if copy and not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(f,dest)
        assert f.read_bytes() == dest.read_bytes()


def calibrate():
    """One uniformly sampled valid start per training game. No validation positions."""
    f,b,_,_ = [a.astype("f4") for a in unpack(REF,SHAPES)]
    f = np.pad(f,((0,1),(0,0)))
    w,bias,v,c = [a.astype("f4") for a in unpack(REF.with_suffix(".predictor"),HEAD)]
    rng = np.random.default_rng(42)
    drift, swings = [], []
    def mirror(p):
        return np.where(p==768,p,((p+384)%768)^56)
    for shard in range(4,12):
        with np.load(ROOT/f"data/shard{shard:03d}.npz") as data:
            valid = data["valid"]
            games = np.split(valid, np.flatnonzero(np.diff(valid)>1)+1)
            assert len(games)==500
            ids = np.array([rng.choice(g) for g in games])
            x, labels = data["x"][ids].astype(np.int32), data["y"]
        black = labels[ids,9].astype(bool)
        x[black] = mirror(x[black])
        z = np.clip(np.concatenate([f[p].sum(1)+b for p in (x,mirror(x))],axis=1),0,1)
        y = np.clip(z+np.maximum(z@w.T+bias,0)@v.T+c,0,1)
        drift.extend(np.mean((y-z)**2,axis=1))
        swings.extend(np.abs(labels[ids,0]-labels[ids+4,0]))
    d, u = np.array(drift), np.array(swings)
    q = np.quantile(d,[.25,.5,.75])
    print("Training games",len(d),"drift quartiles",q)
    assert np.round(q[[0,2]],4).tolist() == [.0008,.0028]
    for g in np.array_split(np.argsort(d),4):
        print("Median absolute 4-ply annotation change (cp)",round(float(np.median(u[g])*100),2),
              "fraction over 50 cp",float((u[g]>.5).mean()))


def build(tmp):
    for name in ("nnue.hpp","project.hpp","vendor/chess.hpp"):
        (tmp/name).parent.mkdir(exist_ok=True)
        shutil.copyfile(HERE/name,tmp/name)
    main = (HERE/"main.cpp").read_text(encoding="utf8")
    main = change(main,"JEPAfish 384 NNUE","JEPAfish Super 384")
    main = change(main,"default plain","default tuned")
    main = change(main,"        auto it=find(modes.begin()",'''        if(v!="tuned" && v!="fixed" && v!="super" && v!="classic4")
            throw invalid_argument("expected tuned, fixed, super or classic4");
        auto it=find(modes.begin()''')
    main = change(main,'for(auto& k:modes) cout<<" var "<<k;',
                  'cout<<" var tuned var fixed var super var classic4";')
    (tmp/"main.cpp").write_text(main,encoding="utf8")
    s = (HERE/"search.hpp").read_text(encoding="utf8")
    # Use the standard fixed-four predictor path, without any adaptive-horizon
    # conditioning. FORESIGHT is the original bounded root adjustment verbatim.
    s = change(s,"LEAF, JEPAONLY, BOTH, ROOTLEAF,","LEAF, JEPAONLY, BOTH, ROOTLEAF, FIXED, SUPER,")
    s = change(s,'"leaf","jepaonly","both","rootleaf"','"leaf","jepaonly","both","rootleaf","fixed","super"')
    s = change(s,'"foresight"','"classic4"')
    s = change(s,"Mode mode=PLAIN;","Mode mode=TUNED;")
    s = change(s,"return mode==TUNED || mode==GUIDED","return mode==FIXED || mode==SUPER || mode==TUNED || mode==GUIDED")
    s = change(s,"return predictive() || atFrontier();","return mode==SUPER || predictive() || atFrontier();")
    s = change(s,"    int predictions,horizon=4;",'''    int predictions,horizon=4;
    int windowCp=0,attempts=0,retries=0,failLow=0,failHigh=0;
    double driftMse=0;''')
    s = change(s,"        int reached=0,score=0,stable=0;",'''        windowCp=attempts=retries=failLow=failHigh=0;
        driftMse=0;
        if(mode==FIXED) windowCp=40;
        if(mode==SUPER) {
            const auto y=forecast(x,4);
            ++predictions;
            for(size_t i=0;i<x.size();++i) {
                const double d=double(y[i])-double(x[i]);
                driftMse+=d*d;
            }
            driftMse/=x.size();
            windowCp=driftMse<=.0008 ? 20 : driftMse>=.0028 ? 60 : 40;
        }
        int reached=0,score=0,stable=0;''')
    # Failed bounds never replace the last completed score, move or PV. The
    # retry shares the node counter, clock and TT with the first attempt.
    s = change(s,"            int s=search(d,-INF,INF,0);",'''            int s;
            if(d>=4 && windowCp && abs(score)<MATE-MAXPLY-windowCp) {
                const int lo=score-windowCp, hi=score+windowCp;
                ++attempts;
                s=search(d,lo,hi,0);
                if(!stop && (s<=lo || s>=hi)) {
                    ++retries;
                    if(s<=lo) ++failLow; else ++failHigh;
                    s=search(d,-INF,INF,0);
                }
            } else s=search(d,-INF,INF,0);''')
    # No diagnostic-only forecast. Counts cover the real inference workload.
    begin = s.index("        if(pred) out<<",s.index("#elif defined(JEPA_DRIFT)",s.index("    void report(")))
    end = s.index("\n#endif",begin)
    s = s[:begin]+r'''        out<<",\"driftMse\":";
        if(mode==SUPER) {
            const auto precision=out.precision(12);
            out<<driftMse;
            out.precision(precision);
        } else out<<"null";
        out<<",\"windowCp\":"<<windowCp<<",\"attempts\":"<<attempts
           <<",\"retries\":"<<retries<<",\"failLow\":"<<failLow<<",\"failHigh\":"<<failHigh;
        if(mode==SUPER || mode==FORESIGHT) out<<",\"horizon\":4";'''+s[end:]
    (tmp/"search.hpp").write_text(s,encoding="utf8")
    compiler = HERE/".compiler/ziglang/zig.exe"
    subprocess.run([compiler,"c++","-std=c++17","-O3","-DNDEBUG","-march=haswell",
                    "-ffp-contract=fast","-fno-math-errno","-fno-trapping-math","-DJEPA_WIDTH384",
                    "-s","main.cpp","-o",EXE.name],cwd=tmp,check=True)
    return tmp/EXE.name


def verify(exe):
    w, pred = unpack(NET,SHAPES), unpack(PRED,HEAD)
    boards = [chess.Board(f) for f in CASES]
    limit = "go nodes 8000"
    baseline = list(run(REF,"tuned",boards,limit,BASE))
    classic = list(run(NET,"foresight",boards,limit,BASE))
    for mode in ("tuned","classic4","fixed","super"):
        retries = attempts = calls = 0
        widths = set()
        for i,(b,move,info,lines) in enumerate(run(NET,mode,boards,limit,exe)):
            assert move in b.legal_moves and info["mode"] == mode
            assert info["blendCp"] == baseline[i][2]["blendCp"]
            assert info["predictions"] == (b.legal_moves.count() if mode=="classic4" else int(mode=="super"))
            assert "forecast" not in info
            assert info.get("horizon") == (4 if mode in ("classic4","super") else None)
            assert info["retries"] == info["failLow"]+info["failHigh"] <= info["attempts"]
            assert all(0<int(s.split()[-1])<=8000 for s in lines)
            if mode in ("tuned","classic4"):
                _,expected,meta,trace = (baseline if mode=="tuned" else classic)[i]
                assert move == expected and lines == trace
                for k in ("tt","current","predictions","forecastBiasCp","forecastDeltaCp"):
                    assert info.get(k)==meta.get(k)
                assert info["attempts"] == 0
            if mode=="super":
                x = embed(b,w,b.turn)
                drift = float(np.mean((forecast(x,pred)-x)**2))
                assert abs(info["driftMse"]-drift)<1e-7
                assert info["windowCp"] == (20 if drift<=.0008 else 60 if drift>=.0028 else 40)
            else:
                assert info["driftMse"] is None and info["windowCp"] == (40 if mode=="fixed" else 0)
            retries += info["retries"]
            attempts += info["attempts"]
            calls += info["predictions"]
            widths.add(info["windowCp"])
        if mode in ("super","fixed"):
            assert attempts and retries
        print(mode,len(boards),"boards, calls",calls,"half-widths",sorted(widths),
              "attempts",attempts,"retries",retries,flush=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--calibrate",action="store_true")
    group.add_argument("--verify-only",action="store_true")
    args = parser.parse_args()
    if args.calibrate:
        calibrate()
    elif args.verify_only:
        weights()
        verify(EXE)
    else:
        weights(copy=True)
        with tempfile.TemporaryDirectory(prefix="jepafish-super384-") as folder:
            binary = build(Path(folder))
            verify(binary)
            shutil.copyfile(binary,EXE)
        print(EXE,EXE.stat().st_size)
