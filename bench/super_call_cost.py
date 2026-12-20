"""Time the exact Super four-ply forecast and drift on 500 pre-encoded boards.

The single-threaded temporary C++ program verifies every result against the
saved Super run. No positions, model loads, shuffles or UCI I/O are timed.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT/"engine"
COMPILER = ENGINE/".compiler/ziglang/zig.exe"
SOURCE = ROOT/"runs/super384/quality.json"
OVERHEAD = SOURCE.with_name("overhead.json")
OUT = SOURCE.with_name("kernel.json")
NET = ROOT/"models/super384/live.nnue"
PRED = NET.with_suffix(".nnue.pred")
SEED, WARMUP, BLOCKS, COUNT = 1303, 5, 201, 500
FLAGS = ["-std=c++17","-O3","-DNDEBUG","-march=haswell","-ffp-contract=fast",
         "-fno-math-errno","-fno-trapping-math","-DJEPA_WIDTH384","-s"]

CODE = r'''
#include "nnue.hpp"
#include <atomic>
#include <chrono>
#include <iomanip>
#include <numeric>
#include <random>
#include <vector>

using namespace jepa;
using Timer=std::chrono::steady_clock;
static volatile double observed;

// Same arithmetic as the Super root. Every result is consumed after timing.
__attribute__((noinline)) double drift(const Vector& x) {
    const auto y=forecast(x,4);
    double sum=0;
    for(size_t i=0;i<x.size();++i) {
        const double d=double(y[i])-double(x[i]);
        sum+=d*d;
    }
    return sum/x.size();
}

int main(int argc, char** argv) {
    if(argc!=6) return 1;
    const int count=stoi(argv[2]),warmup=stoi(argv[3]),blocks=stoi(argv[4]);
    loadNetwork(argv[1]);
    if(!net || !pred || flex || defaultHorizon!=4 || N!=192) return 2;
    mt19937 gen(stoul(argv[5]));
    vector<Vector> inputs;
    vector<double> ref(count),got(count);
    vector<int> order(count);
    iota(order.begin(),order.end(),0);
    for(int i=0;i<count;++i) {
        string fen;
        if(!(cin>>ref[i]) || !getline(cin>>ws,fen)) return 3;
        Board b;
        if(!b.setFen(fen)) return 4;
        Acc acc;
        acc.reset(b);
        inputs.push_back(acc.embed(b.sideToMove()));
    }
    vector<long long> ns;
    double maxError=0;
    for(int block=-warmup;block<blocks;++block) {
        shuffle(order.begin(),order.end(),gen);
        const auto start=Timer::now();
        atomic_signal_fence(memory_order_seq_cst);
        for(int i:order) got[i]=drift(inputs[i]);
        atomic_signal_fence(memory_order_seq_cst);
        const auto end=Timer::now();
        double checksum=0;
        for(int i=0;i<count;++i) {
            if(!std::isfinite(got[i])) return 5;
            maxError=max(maxError,abs(got[i]-ref[i]));
            checksum+=got[i]*(i+1);
        }
        if(maxError>1e-10) return 6;
        observed=checksum;
        if(block>=0) ns.push_back(chrono::duration_cast<chrono::nanoseconds>(end-start).count());
    }
    cout<<setprecision(17)<<maxError<<' '<<observed<<'\n';
    for(auto t:ns) cout<<t<<'\n';
}
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(rows):
    stream = "".join(f'{r["players"]["super"]["driftMse"]} {r["fen"]}\n' for r in rows)
    with tempfile.TemporaryDirectory(prefix="super384-forecast-") as folder:
        tmp = Path(folder)
        (tmp/"vendor").mkdir()
        for name in ("nnue.hpp","vendor/chess.hpp"):
            shutil.copyfile(ENGINE/name,tmp/name)
        (tmp/"cost.cpp").write_text(CODE,encoding="utf8")
        exe = tmp/"cost.exe"
        subprocess.run([COMPILER,"c++",*FLAGS,"cost.cpp","-o",exe.name],cwd=tmp,check=True,timeout=180)
        proc = subprocess.run([exe,NET,str(COUNT),str(WARMUP),str(BLOCKS),str(SEED)],cwd=tmp,
                              check=True,input=stream,text=True,capture_output=True,timeout=60)
    first,*times = proc.stdout.splitlines()
    error,checksum = map(float,first.split())
    return dict(blockNs=list(map(int,times)),maxDriftError=error,weightedChecksum=checksum)


def main(check):
    src = json.loads(SOURCE.read_bytes())
    previous = json.loads(OVERHEAD.read_bytes())
    rows = src["boards"]
    assert len(rows)==COUNT==len({r["source"] for r in rows})
    assert all(r["players"]["super"]["predictions"]==1 for r in rows)
    files = (Path(__file__).resolve(),ENGINE/"nnue.hpp",ENGINE/"vendor/chess.hpp",
             ENGINE/"super384.py",NET,PRED,SOURCE,OVERHEAD)
    hashes = {p.relative_to(ROOT).as_posix():sha(p) for p in files}
    for d in (src,previous):
        for k in d["hashes"].keys() & hashes.keys():
            assert d["hashes"][k]==hashes[k]
    assert NET.read_bytes()==(ROOT/"models/dozen-million/dozen.nnue").read_bytes()
    assert PRED.read_bytes()==(ROOT/"models/dozen-million/dozen.predictor").read_bytes()
    if check:
        saved = json.loads(OUT.read_bytes())
        raw = saved["measurements"]
    else:
        raw = measure(rows)
    assert 0<=raw["maxDriftError"]<=1e-10
    reference = sum((i+1)*r["players"]["super"]["driftMse"] for i,r in enumerate(rows))
    assert math.isclose(reference,raw["weightedChecksum"],abs_tol=1e-7,rel_tol=0)
    us = sorted(ns/COUNT/1000 for ns in raw["blockNs"])
    assert len(us)==BLOCKS and us[0]>0
    def quantile(q):
        i = q*(len(us)-1)
        return us[int(i)]+(i-int(i))*(us[math.ceil(i)]-us[int(i)])
    median = quantile(.5)
    fixed = previous["timing"]["meanOfBoardMedians"]["fixedUs"]
    result = dict(hashes=hashes,compiler="zig c++",flags=FLAGS,threads=1,boards=COUNT,warmupBlocks=WARMUP,
        measuredBlocks=BLOCKS,seed=SEED,calls=COUNT*BLOCKS,forecastPly=4,parameters=49600,
        medianUs=median,p95Us=quantile(.95),p05Us=quantile(.05),meanUs=sum(us)/len(us),
        fixed8kWallUs=fixed,medianPctOfFixed8kWall=100*median/fixed,measurements=raw,
        method="Single-threaded native forecast(x,4) and squared latent drift over all 384 components. "
               "Each block shuffles the 500 pre-encoded positions. Quantiles describe block means "
               "per call. All outputs verified against the saved UCI drift after each block. "
               "Includes loop, indexing, function call and result stores. Excludes loading, encoding, "
               "shuffle, output checks, search, window assignment and UCI. Warm predictor weights and "
               "repeated calls differ from one forecast after a search. Concurrent load affects timing. "
               "The percentage of historical 8k wall time is a scale comparison, not attribution.")
    if check:
        assert saved==result
        print("Verified",OUT)
    else:
        OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("microseconds per call median",median,"p95",result["p95Us"],"mean",result["meanUs"],
          "fixed 8k wall %",result["medianPctOfFixed8kWall"],"max drift error",raw["maxDriftError"])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    main(parser.parse_args().check)
