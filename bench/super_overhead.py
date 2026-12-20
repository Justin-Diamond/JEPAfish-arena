"""Paired cold timings of one live forecast with an unchanged 40 cp half-window."""
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns
import argparse
import json
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import chess
import numpy as np
from super384_quality import (ROOT, EXE, NET, PRED, BOOT, SEED, BUDGET, DEPTH,
                              OUT as SOURCE, hash_file, read, send, start)

OUT = SOURCE.with_name("overhead.json")
N, BUDGET_TEST, TRIALS = 150, 8000, 3
MODES = ("fixed","super")


def trial(e, board, mode):
    send(e,f"setoption name Mode value {mode}")
    send(e,"ucinewgame")
    send(e,"position fen "+board.fen())
    send(e,"isready")
    assert read(e)=="readyok"
    lines = []
    before = perf_counter_ns()
    send(e,f"go nodes {BUDGET_TEST}")
    while True:
        line = read(e)
        if line.startswith("bestmove "):
            elapsed = perf_counter_ns()-before
            move = line.split()[1]
            break
        lines.append(line)
    # Parse only after the timing interval. Compare every completed depth and
    # the last interrupted search report, including full PV, mate and TT data.
    trace = []
    for line in lines:
        if line.startswith("info depth "):
            a = line.split()
            trace.append(a[:a.index("nps")]+a[a.index("hashfull"):])
        elif line.startswith("info string jepa "):
            meta = json.loads(line.removeprefix("info string jepa "))
    assert meta["mode"] == mode and meta["windowCp"] == 40
    assert meta["predictions"] == int(mode=="super")
    assert move == trace[-1][trace[-1].index("pv")+1] and board.parse_uci(move) in board.legal_moves
    assert all(0<int(a[a.index("nodes")+1])<=BUDGET_TEST for a in trace)
    same = {k:v for k,v in meta.items() if k not in ("mode","driftMse","predictions","horizon")}
    return elapsed, dict(move=move,trace=trace,common=same)


def measure(sample):
    rows = []
    with ExitStack() as stack:
        engine = start(stack,EXE,NET,"fixed",16)
        for j,r in enumerate(sample):
            b = chess.Board(r["fen"])
            reference = None
            times = {k:[] for k in MODES}
            for t in range(TRIALS):
                for k in (MODES if (j+t)%2==0 else MODES[::-1]):
                    elapsed, result = trial(engine,b,k)
                    times[k].append(elapsed)
                    if reference is None:
                        reference = result
                    assert result==reference, (r["index"],t,k)
            rows.append(dict(index=r["index"],source=r["source"],first=MODES[j%2],
                             ns=times,**reference))
            if (j+1)%25==0:
                print("Matched",j+1,"boards",flush=True)
    return rows


def draws(n):
    return np.random.default_rng(SEED).integers(n,size=(BOOT,n))


def estimate(x, samples):
    return dict(value=round(float(x),6),ci95=np.quantile(samples,[.025,.975]).round(6).tolist())


def timing(rows):
    ix = draws(len(rows))
    a,b = (np.array([r["ns"][k] for r in rows])/1000 for k in MODES)
    assert a.shape==b.shape==(N,TRIALS) and min(a.min(),b.min())>0
    def comparison(f,s):
        fmean,smean = f[ix].mean(1),s[ix].mean(1)
        return dict(fixedUs=round(float(f.mean()),4),superUs=round(float(s.mean()),4),
                    extraUs=estimate((s-f).mean(),smean-fmean),
                    ratio=estimate(s.mean()/f.mean(),smean/fmean))
    return dict(meanOfBoardMedians=comparison(np.median(a,axis=1),np.median(b,axis=1)),
                meanAllTrials=comparison(a.mean(1),b.mean(1)),
                medianPairedExtraUs=estimate(np.median(b-a),np.median((b-a)[ix],axis=(1,2))),
                medianPairedRatio=estimate(np.median(b/a),np.median((b/a)[ix],axis=(1,2))))


def groups(rows):
    result = {}
    for width in (20,40,60,"all"):
        group = [r for r in rows if width=="all" or r["players"]["super"]["windowCp"]==width]
        ix = draws(len(group))
        entry = result[str(width)] = dict(n=len(group))
        for section in ("players","fixedDepth"):
            def values(field):
                return [np.asarray([r[section][k][field] for r in group]) for k in MODES]
            f,s = values("move")
            diff = entry[section] = dict(changed=int((s!=f).sum()),
                changedIndices=[r["index"] for r,c in zip(group,f!=s) if c])
            for field in ("nodes","depth","retries","attempts")+(("loss_cp",) if section=="players" else ()):
                f,s = values(field)
                d = s-f
                diff[field] = dict(fixed=round(float(f.mean()),6),super=round(float(s.mean()),6),
                                    delta=estimate(d.mean(),d[ix].mean(1)),
                                    less=int((d<0).sum()),more=int((d>0).sum()))
                if field=="nodes":
                    diff["nodesPct"] = round(float(100*d.mean()/f.mean()),5)
            if width==40:
                for r in group:
                    f,s = (r[section][k] for k in MODES)
                    assert all(f[k]==s[k] for k in ("trace","move","depth","nodes","attempts","retries"))
    return result


def main(check):
    src = json.loads(SOURCE.read_bytes())
    assert src["budget"]==BUDGET==16000 and src["depth"]==DEPTH==5
    assert len(src["boards"])==500==len({r["source"] for r in src["boards"]})
    hashes = {f.relative_to(ROOT).as_posix():hash_file(f) for f in
              (EXE,NET,PRED,SOURCE,Path(__file__).resolve(),ROOT/"bench/super384_quality.py")}
    for f in (EXE,NET,PRED,ROOT/"bench/super384_quality.py"):
        key = f.relative_to(ROOT).as_posix()
        assert hashes[key]==src["hashes"][key], key
    eligible = [r for r in src["boards"] if r["players"]["super"]["windowCp"]==40]
    sample = [eligible[i] for i in np.random.default_rng(SEED).permutation(len(eligible))[:N]]
    if check:
        saved = json.loads(OUT.read_bytes())
        rows = saved["boards"]
    else:
        rows = measure(sample)
    for j,(m,r) in enumerate(zip(rows,sample,strict=True)):
        assert (m["index"],m["source"],m["first"])==(r["index"],r["source"],MODES[j%2])
        assert m["move"] in (move.uci() for move in chess.Board(r["fen"]).legal_moves)
        assert m["common"]["windowCp"]==40 and m["trace"]
    result = dict(hashes=hashes,seed=SEED,eligible=len(eligible),positions=N,trials=TRIALS,
        budget=BUDGET_TEST,workers=1,threads=1,hashMb=16,pairedSearches=N*TRIALS,bootstrapDraws=BOOT,
        panelBudget=BUDGET,panelDepth=DEPTH,timing=timing(rows),driftGroups=groups(src["boards"]),boards=rows,
        method="Seeded sample without replacement from the 40 cp group. One engine process and one "
               "loaded evaluator. Reset hash and history before every search. Alternate pair order "
               "by trial and board, 225 pairs per order. All six traces per board agree on scores, PV, "
               "depths, nodes and common telemetry. Timing spans go to bestmove, including UCI overhead. "
               "Primary estimate averages per-board median timings. Ratios are super divided by fixed, "
               "deltas are super minus fixed. Resample whole boards with replacement for paired "
               "percentile intervals. Panel groups reuse the original 500 observations, players at "
               "16k nodes and fixedDepth at depth 5. Intervals have no multiplicity adjustment. "
               "Concurrent games and process scheduling can mask the single forecast's cost.")
    if check:
        assert result==saved
        print("Verified",OUT)
    else:
        OUT.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    print(json.dumps(result["timing"]))
    for w,g in result["driftGroups"].items():
        p,d = g["players"],g["fixedDepth"]
        print(w,g["n"],"16k changed",p["changed"],"depth",p["depth"]["delta"]["value"],
              "retries",p["retries"]["delta"]["value"],"loss",p["loss_cp"]["delta"]["value"],
              "depth5 changed",d["changed"],"nodes%",d["nodesPct"],"retries",d["retries"]["delta"]["value"])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    main(parser.parse_args().check)
