"""Cold 16k decisions on the same 500 positions as presearch_quality.py."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
from queue import SimpleQueue
from time import monotonic, sleep

import chess.engine
import numpy as np

from presearch_quality import (ROOT, OUT as SOURCE, BOOT, SEED, COUNT, CAP, JUDGE_NODES,
    OPTIONS, STOCKFISH, hash_file, evaluate, start, search, loss, BUDGET, SMALL, WIDE, EXE, NAMED)

OUT = SOURCE.with_name("dozen_quality.json")
PRE = ROOT / "models/presearch12"
JOBS = 2
SHARED, THREE = PRE/"shared520.nnue", PRE/"three520.nnue"
LIVE = ("ordering", "order6", "three", "foresight")
PLAYERS = {
    "off": (SMALL, NAMED/"dozen.nnue", "tuned"),
    "ordering": (EXE, SHARED, "ordering"),
    "order6": (EXE, SHARED, "order6"),
    "three": (EXE, THREE, "ordering"),
    "foresight": (EXE, SHARED, "foresight"),
    "dozen712": (WIDE, NAMED/"dozen712.nnue", "tuned"),
    "dozen384": (ROOT/"engine/jepa-384.exe", NAMED/"dozen384.nnue", "tuned"),
}


def panel(rows, names):
    ready = SimpleQueue()
    began = monotonic()
    print("Starting", *names, flush=True)
    with ExitStack() as stack:
        for _ in range(JOBS):
            engines = {k: start(stack, *PLAYERS[k], 16) for k in names}
            sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH), cwd=str(STOCKFISH.parent), timeout=90))
            assert sf.id["name"] == "Stockfish 19"
            sf.configure(OPTIONS)
            ready.put((engines, sf))

        def run(item):
            i, row = item
            b = chess.Board(row["fen"])
            engines, sf = ready.get()
            try:
                j = i % len(names)
                players = row["players"]
                for k in names[j:]+names[:j]:
                    # The three widths share the same UCI 'tuned' contract.
                    players[k] = search(engines[k], b, k if k in LIVE else "off")
                    if k in LIVE:
                        assert players[k]["horizon"] in (4,6,8)
                if "off" in names:
                    assert all(players[k]["blend_cp"] == players["off"]["blend_cp"] for k in LIVE)
                for m in sorted({players[k]["move"] for k in names} - row["judge"].keys()):
                    row["judge"][m] = evaluate(sf, b, JUDGE_NODES, chess.Move.from_uci(m))
                for k in names:
                    players[k].update(loss(row, players[k]["move"]))
            finally:
                ready.put((engines, sf))

        with ThreadPoolExecutor(JOBS) as pool:
            for i, _ in enumerate(pool.map(run, enumerate(rows)), 1):
                if i == 1 or i % 100 == 0:
                    print(i, round(monotonic()-began, 1), "s", flush=True)


def collect():
    src = json.loads(SOURCE.read_bytes())
    assert src["judge_options"] == OPTIONS and src["cap"] == CAP
    assert src["judge_nodes"] == JUDGE_NODES == 60000 and src["budget"] == BUDGET == 16000
    assert src["bootstrap"]["seed"] == SEED and src["bootstrap"]["draws"] == BOOT
    assert src["analysis_sha256"] == hash_file(ROOT/"bench/presearch_quality.py")
    assert all(hash_file(ROOT/k) == v for k,v in src["sha256"].items())
    assert src["judge_searches"] == sum(1+len(r["judge"]) for r in src["boards"])
    assert src["engines"]["off"] == ["engine/jepa-520.exe","models/named/structure-nq.nnue","tuned"]
    assert SHARED.read_bytes() == THREE.read_bytes() == PLAYERS["off"][1].read_bytes()
    rows = src["boards"]
    assert len(rows) == COUNT == 500 == len({r["source"] for r in rows})
    for row in rows:
        row["players"] = {"nq10": row["players"]["off"]}
    hashes = {}
    def record(path):
        hashes[path.relative_to(ROOT).as_posix()] = hash_file(path)
    for path in (SOURCE, STOCKFISH, PRE/"training.json", ROOT/"bench/presearch_quality.py",
                 ROOT/"bench/single_quality.py", NAMED/"structure-nq.nnue"):
        record(path)
    # Keep timing groups consistent when rerunning after all exports are ready.
    groups = [["off", *LIVE], ["dozen712", "dozen384"]]
    for names in groups:
        for name in names:
            exe, net, mode = PLAYERS[name]
            for _ in range(300):
                if exe.is_file() and net.is_file() and (mode != "tuned" or net.with_suffix(".json").is_file()):
                    break
                sleep(1)
            record(exe)
            record(net)
            pred = net.with_suffix(".nnue.pred")
            if mode == "tuned":
                meta = net.with_suffix(".json")
                details = json.loads(meta.read_bytes())
                assert not pred.exists() and details["training_games"] == 48000
                assert details["sha256"] == hash_file(net)
                record(meta)
            else:
                assert pred.stat().st_size == 4*67144*(1 if net == SHARED else 3)
                record(pred)
        panel(rows, names)
    assert all(hash_file(ROOT/k) == v for k,v in hashes.items())
    engines = {k:[p.relative_to(ROOT).as_posix() for p in args[:2]]+[args[2]] for k,args in PLAYERS.items()}
    engines["nq10"] = src["engines"]["off"]
    return dict(sha256=hashes, positions=COUNT, jobs=JOBS, budget=BUDGET, threads_per_engine=1,
        player_hash_mb=16, judge="Stockfish 19", judge_options=OPTIONS, judge_nodes=JUDGE_NODES,
        cap=CAP, bootstrap=src["bootstrap"], engines=engines, groups=groups,
        reused_judge_searches=src["judge_searches"], judge_searches=sum(1+len(r["judge"]) for r in rows),
        method=src["method"], boards=rows)


def complete(result):
    rows = result["boards"]
    draws = np.random.default_rng(SEED).integers(COUNT, size=(BOOT, COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1), [.025,.975]).round(5).tolist()
    means, players, pairs = {}, {}, []
    for k in ("nq10", *PLAYERS):
        data = [r["players"][k] for r in rows]
        for row, a in zip(rows,data):
            assert all(a[f] == v for f,v in loss(row,a["move"]).items())
        x = players[k] = {f: np.asarray([a[f] for a in data]) for f in data[0]}
        m = means[k] = dict(match_pct=round(float(x["match"].mean()*100), 5))
        for label, f in (("acpl","loss_cp"), ("forced_acpl","forced_loss_cp"), ("mean_depth","depth"),
                         ("mean_nodes","nodes"), ("mean_uci_ms","uci_ms"), ("mean_wall_ms","wall_ms"),
                         ("mean_calls","calls")):
            m[label] = round(float(x[f].mean()), 5)
            m[label+"_95"] = ci(x[f])
        if x["calls"].sum():
            m["mean_horizon"] = float(x["horizon"].mean())
            m["forecast_horizons"] = dict(sorted(Counter(str(h) for h in x["horizon"]).items()))
        print(k, m["acpl"], m["match_pct"], m["mean_depth"], m["mean_wall_ms"], flush=True)
    for a,b in combinations(players, 2):
        x,y = players[a], players[b]
        d = x["loss_cp"] - y["loss_cp"]
        changed = x["move"] != y["move"]
        forced = y["forced_cp"] - x["forced_cp"]
        assert not d[~changed].any() and not forced[~changed].any()
        pairs.append(dict(earlier=a, later=b, changed=int(changed.sum()),
            acpl_saved=round(float(d.mean()),5), acpl_saved_95=ci(d),
            depth_added=round(float((y["depth"]-x["depth"]).mean()),5),
            forced_cp_gain=round(float(forced.mean()),5), forced_cp_gain_95=ci(forced),
            forced_better_10cp=int((forced>=10).sum()), forced_worse_10cp=int((forced<=-10).sum())))
    result.update(means=means, summary=pairs, analysis_sha256=hash_file(Path(__file__)),
        notes="nq10 reuses structure-nq from presearch_quality.json. Its times are historical. "
              "off is the new 520 baseline. All live modes use identical 520 weights. Engines rotate "
              "within each group. Times are load-sensitive. Intervals are per comparison without "
              "multiplicity correction. The panel measures move choices and cannot establish Elo.")
    OUT.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n", encoding="utf8")
    print("New judge searches",result["judge_searches"]-result["reused_judge_searches"])


if __name__ == "__main__":
    complete(collect())
