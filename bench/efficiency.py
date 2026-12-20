"""One active UCI search at a time, with the Arena stopped and balanced ordering."""
from contextlib import ExitStack
from itertools import permutations
import json
from pathlib import Path
import random
import shutil
from tempfile import TemporaryDirectory
import numpy as np

from influence import positions, BOOK
from speed import ROOT, digest, start, search

ARMS = ["Benchmark NNUE","JEPA training only","JEPAfish"]
MODES = ["tuned","tuned","foresight"]
EXE = ROOT / "engine/jepa.exe"


def summarize(trials):
    # Keep all repeats and all variants together when resampling a board.
    metrics = {}
    ns = np.array([row["times_ns"] for row in trials]).mean(axis=1)
    counts = np.array([row["nodes"] for row in trials])
    for i, key in enumerate(ARMS):
        metrics[key] = dict(mean_ms=float(ns[:,i].mean()/1e6),
                            median_ms=float(np.median(ns[:,i])/1e6),
                            nps=round(counts[:,i].sum()*1e9/ns[:,i].sum()),
                            nodes=int(counts[:,i].sum()))
    ix = np.random.default_rng(112).integers(len(trials),size=(5000,len(trials)))
    for a,b,key in ((0,1,"training"),(1,2,"forecast"),(0,2,"full")):
        diff = 100*(ns[ix,b].sum(1)/ns[ix,a].sum(1)-1)
        metrics[key] = dict(ms_change_pct=float(100*(ns[:,b].sum()/ns[:,a].sum()-1)),
                            ci95_pct=np.quantile(diff,[.025,.975]).tolist(),
                            node_change_pct=float(100*(counts[:,b].sum()/counts[:,a].sum()-1)))
    return metrics


def run():
    models = ROOT / "models"
    net = models / "JEPAfish-v1.nnue"
    base = models / "million-baseline.nnue"
    assert (models / "million-jepa.nnue").read_bytes() == net.read_bytes()
    output = dict(arms=ARMS, threads=1,hash_mib=16,seed=112,
                  sha256={p.name:digest(p) for p in (EXE,BOOK,net,base,Path(str(net)+".pred"))},
                  method="Wall time UCI go to bestmove. All three engines warm. Each board starts a new game with an empty hash. One search at a time.",
                  budgets={})
    boards = list(positions())
    assert len(boards) == 300
    order = list(permutations(range(3))) * 50
    random.Random(112).shuffle(order)
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        bare = Path(tmp)/"trained.nnue"
        shutil.copyfile(net,bare)
        engines = [start(stack,EXE,p,k,16) for p,k in zip([base,bare,net], MODES)]
        for i, eng in enumerate(engines):
            for _, board in boards[:5]:
                search(eng,board,8000,MODES[i])
        for nodes, depth, reps in [(8000,None,3),(60000,None,3),(None,6,1),(None,8,1)]:
            tag = f"N{nodes}" if nodes else f"D{depth}"
            trials = []
            for i,(name,board) in enumerate(boards):
                reference = {}
                times = []
                for rep in range(reps):
                    row = [None]*3
                    sequence = order[i][rep:]+order[i][:rep]
                    for k in sequence:
                        ans = search(engines[k],board,nodes,MODES[k],depth=depth)
                        row[k] = ans.pop("wall_ns")
                        assert reference.setdefault(k,ans)==ans, (tag,name,k)
                        assert (ans["nodes"]==nodes if nodes else ans["depth"]==depth) or ans["score"].startswith("mate ")
                    times.append(row)
                trials.append(dict(opening=name,order=order[i],times_ns=times,
                                   nodes=[reference[k]["nodes"] for k in range(3)],
                                   moves=[reference[k]["bestmove"] for k in range(3)]))
            metrics = summarize(trials)
            output["budgets"][tag] = dict(summary=metrics, trials=trials)
            print(tag, json.dumps(metrics),flush=True)
    earlier = json.loads((ROOT/"bench/forecast_cost_1m.json").read_bytes())
    for d in ("6","8"):
        for new,old in zip(output["budgets"]["D"+d]["trials"],earlier["depths"][d]["trials"]):
            assert new["opening"]==old["opening"]
            assert new["nodes"][1:]==[old[k]["nodes"] for k in ("off","on")]
            assert new["moves"][1:]==[old[k]["bestmove"] for k in ("off","on")]
    (ROOT / "bench/efficiency.json").write_text(json.dumps(output,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")


if __name__ == "__main__":
    run()
