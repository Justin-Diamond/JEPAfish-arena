"""Fresh 200-opening OpenBench confirmation of Super JEPAfish vs Fixed window.

Run from the project root with .venv/Scripts/python.exe -B -u bench/super_confirm.py.
Use --prepare to write and validate the filtered book only. --check recomputes the
statistics from the audited trials without registering another OpenBench test.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import chess
import run as arena
from openbench_local import ROOT, digest

HERE = ROOT / "runs/super384"
TARGET = ROOT / "bench/target400.txt"
PRIOR = ROOT / "bench/final50.txt"
BOOK = ROOT / "bench/super-confirm200.txt"
OUT = HERE / "confirmation.json"
MODEL = ROOT / "models/super384/live.nnue"
ENGINE = ROOT / "engine/super384.exe"
ORIGINAL = {"nodes":572, "time":556}
SIDES = ("dev", "base")
COLORS = ("white", "black")
FIELDS = ("depth", "nodes", "predictions", "attempts", "retries", "failLow", "failHigh", "timeMs")
SEED = 701
DRAWS = 5000


def read(path):
    return json.loads(path.read_bytes())


def opening_rows(path):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        title, san = map(str.strip, line.split("|", 1))
        b = chess.Board()
        for move in san.split():
            b.push_san(move)
        assert b.is_valid() and not b.is_game_over() and b.ply() < 300
        yield title, " ".join(b.fen().split()[:4]), san


def book(check=False):
    old = list(opening_rows(PRIOR))
    names = {r[0] for r in old}
    fens = {r[1] for r in old}
    assert len(old) == len(names) == len(fens) == 50
    new = []
    for title, fen, san in opening_rows(TARGET):
        if title not in names and fen not in fens:
            names.add(title)
            fens.add(fen)
            new.append(f"{title} | {san}\n")
        if len(new) == 200:
            break
    assert len(new) == 200 and len(names) == len(fens) == 250
    raw = "".join(new).encode()
    if not BOOK.exists() and not check:
        with BOOK.open("xb") as handle:
            handle.write(raw)
    assert BOOK.read_bytes() == raw
    print("Book verified. 200 fresh starts and 50 prior starts, all distinct by title and position.",flush=True)


def settings(kind):
    return arena.options(["--games","400","--jobs","4","--book",str(BOOK),"--hash","16",
        "--seed",str(SEED),"--no-feed","--no-adjudication","--max-plies","300",
        "--engine",str(ENGINE),"--dev-model",str(MODEL),"--base-model",str(MODEL),
        "--dev-mode","super","--base-mode","fixed",
        "--dev-label","Super JEPAfish","--base-label","Fixed window",
        *(["--nodes","8000"] if kind=="nodes" else ["--movetime","20"])])


# The unchanged run.py worker totals wall time over each opening pair. Save
# the deltas at the two game boundaries as well, outside the timed region.
_play = arena.play
def split_wall(args, engines, test_id, number, opening, stats, heartbeat=None):
    before = {s:stats[s+"_wall_ns"] for s in SIDES}
    result = _play(args, engines, test_id, number, opening, stats, heartbeat)
    for j,s in enumerate(SIDES):
        color = COLORS[(number-1+j)%2]
        stats[f"{s}_{color}_wall_ns"] = stats[s+"_wall_ns"] - before[s]
    return result


if __name__ == "__mp_main__":
    arena.play = split_wall


def validate(m, kind, old):
    r,c,h = m["results"],m["config"],m["sha256"]
    args = settings(kind)
    args.games = 100 if old else 400
    args.book = PRIOR if old else BOOK
    for k in ("dev_label","base_label","dev_mode","base_mode","hash","seed","max_plies",
              "tc","base_tc","nodes","movetime","no_adjudication","no_feed","games"):
        assert c[k] == getattr(args,k), (k,c[k])
    assert c["book"] == args.book.name and (old or c["jobs"] == 4)
    assert not r["error"] and r["games"] == args.games and r["tc"] == args.tc
    assert r["dev"] == args.dev_label and r["base"] == args.base_label
    assert h["dev"] == h["base"] == digest(MODEL)
    assert h["dev_pred"] == h["base_pred"] == digest(MODEL.with_suffix(".nnue.pred"))
    assert h["engine"] == digest(ENGINE) and h["book"] == digest(args.book)
    assert m["openings"] == [title for title,_ in arena.schedule(args)]
    assert m["openings"] == [p["opening"] for p in m["pairs"]]
    assert len(m["pairs"]) * 2 == args.games


def match(kind,check):
    stem = HERE/f"confirm-{kind}"
    log = stem.with_suffix(".log")
    if not log.exists() and not check:
        print(time.ctime(),"Starting",kind,flush=True)
        with log.open("x",encoding="utf8") as handle:
            subprocess.run([sys.executable,"-B","-u",__file__,"--play",kind],
                           stdout=handle,stderr=subprocess.STDOUT,cwd=ROOT,check=True)
    lines = log.read_text(encoding="utf8").splitlines()
    # Never replay an existing log. Incomplete jobs require inspection.
    r = json.loads(lines[-1])
    test = r["id"]
    m = read(ROOT/f"runs/match-{test}.json")
    assert m["results"] == r
    validate(m,kind,False)
    marker = stem.with_suffix(".verified")
    if not marker.exists() and not check:
        for attempt in range(10):
            audit = subprocess.run([sys.executable,"-B","bench/audit.py",str(test)],cwd=ROOT,
                                   capture_output=True,text=True)
            if audit.returncode == 0:
                break
            if "Still processing" not in audit.stderr or attempt==9:
                raise RuntimeError(audit.stderr)
            time.sleep(4)
        assert audit.stdout.startswith(f"#{test} verified 400 legal games")
        with marker.open("x",encoding="utf8") as handle:
            handle.write(audit.stdout)
    assert marker.read_text(encoding="utf8").startswith(f"#{test} verified 400 legal games")
    pairs = observations(m,False)
    measured = summarize(pairs)
    row = dict(r,scorePct=measured["scorePct"],devStats=measured["devStats"],baseStats=measured["baseStats"],
               byColor=measured["byColor"])
    summary = stem.with_suffix(".json")
    if check or summary.exists():
        assert read(summary)==row
    else:
        arena.snapshot(summary,row)
    print(time.ctime(),kind,test,r["wins"],r["draws"],r["losses"],row["scorePct"],flush=True)
    return test,pairs


def observations(m,old):
    test = m["results"]["id"]
    pairs = []
    for j,pair in enumerate(m["pairs"]):
        data = dict(points=pair["dev_points"], opening=pair["opening"])
        for side in SIDES:
            data[side] = Counter(wallNS=pair[side+"_wall_ns"])
            for color in COLORS:
                split = data[side+color] = Counter()
                if not old:
                    split["wallNS"] = pair[f"{side}_{color}_wall_ns"]
        for game in (2*j+1,2*j+2):
            source = read(ROOT/f"runs/replays/{test}-{game}.json")
            assert source["testId"] == test and source["gameNumber"] == game
            result = re.search(r'^\[Result "(.+)"\]',source["pgn"],re.M)[1]
            wp = {"1-0":1,"1/2-1/2":.5,"0-1":0}[result]
            assert data["points"][(game-1)%2] == (wp if game%2 else 1-wp)
            for ply,frame in enumerate(source["frames"][:-1]):
                entry = frame["engines"][ply%2]
                if not entry:
                    continue
                side = SIDES[(ply+game-1)%2]
                assert entry["ply"] == ply and entry["mode"] == m["config"][side+"_mode"]
                assert entry["predictions"] == (1 if side=="dev" else 0)
                target = data[side+COLORS[ply%2]]
                target["moves"] += 1
                for key in FIELDS:
                    target[key] += entry[key]
        for side in SIDES:
            total = data[side]
            for color in COLORS:
                split = data[side+color]
                for k in ("moves",*FIELDS):
                    total[k] += split[k]
            assert total["nodes"] == pair[side+"_nodes"]
            assert total["timeMs"] == pair[side+"_uci_ms"]
            if not old:
                assert total["wallNS"] == sum(data[side+c]["wallNS"] for c in COLORS)
        pairs.append(data)
    values = [x for p in pairs for x in p["points"]]
    assert [values.count(k) for k in (1,.5,0)] == [m["results"][k] for k in ("wins","draws","losses")]
    return pairs


def stats(pairs,side):
    totals = Counter()
    for pair in pairs:
        totals.update(pair[side])
    moves = totals["moves"]
    wall = totals["wallNS"] if all("wallNS" in p[side] for p in pairs) else None
    return dict(moves=moves,wallNS=wall,ms=round(wall/1e6/moves,5) if wall else None,
                **{k:round(totals[k]/moves,4) for k in FIELDS})


def record(points):
    return dict(games=len(points),wins=points.count(1),draws=points.count(.5),losses=points.count(0),
                scorePct=100*sum(points)/len(points))


def summarize(pairs):
    colors = {}
    for i,c in enumerate(COLORS):
        colors[c] = dict(**record([p["points"][i] for p in pairs]),
                        devStats=stats(pairs,"dev"+c),baseStats=stats(pairs,"base"+COLORS[1-i]))
    return dict(**record([x for p in pairs for x in p["points"]]),
                devStats=stats(pairs,"dev"),baseStats=stats(pairs,"base"),byColor=colors)


def bootstrap(groups, rng):
    """Resample the same whole two-color pairs for each engine and metric."""
    import numpy as np
    rows = [p for group in groups for p in group]
    def draws():
        offset = 0
        for group in groups:
            n = len(group)
            yield rng.integers(offset,offset+n,size=(DRAWS,n))
            offset += n
    ids = np.concatenate(list(draws()),axis=1)
    def interval(samples):
        return np.quantile(samples,[.025,.975]).round(6).tolist()
    x = np.array([p["points"] for p in rows])
    single = x.mean(axis=1)
    score = single[ids].mean(1)
    def elo(p):
        assert np.all((p>0)&(p<1))
        return 400*np.log10(p/(1-p))
    result = summarize(rows)
    result.update(delta=round(float(elo(single.mean())),6),scorePct95=interval(100*score),
                  elo95=interval(elo(score)),scoreGapPp=round(200*float(single.mean())-100,6),
                  scoreGapPp95=interval(200*score-100))
    for i,c in enumerate(COLORS):
        result["byColor"][c]["scorePct95"] = interval(100*x[:,i][ids].mean(1))
    def sampled(side,key):
        a=np.array([p[side][key] for p in rows],dtype=np.float64)
        return a[ids].sum(1)
    metrics = {}
    counts = {s:sampled(s,"moves") for s in SIDES}
    for k in (*FIELDS,"ms"):
        def mean(s):
            return sampled(s,"wallNS" if k=="ms" else k)/counts[s]/(1e6 if k=="ms" else 1)
        difference = mean("dev") - mean("base")
        metrics[k] = dict(delta=round(result["devStats"][k]-result["baseStats"][k],6),
                          interval95=interval(difference))
    result["pairedDifferences"] = metrics
    return result


def main():
    if not __debug__:
        raise RuntimeError("Audit checks require Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--prepare",action="store_true")
    mode.add_argument("--play",choices=list(ORIGINAL),help=argparse.SUPPRESS)
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.play:
        arena.play=split_wall
        arena.run(settings(args.play))
        return
    book(args.check)
    HERE.mkdir(exist_ok=True,parents=True)
    previous = {}
    for kind,test in ORIGINAL.items():
        m=read(ROOT/f"runs/match-{test}.json")
        validate(m,kind,True)
        assert (HERE/f"super-fixed-{kind}.verified").read_text(encoding="utf8").startswith(
                f"#{test} verified 100 legal games")
        assert read(HERE/f"super-fixed-{kind}.json")["id"]==test
        previous[kind] = observations(m,True)
    if args.prepare:
        return
    import numpy as np
    result = dict(complete=False,book=BOOK.name,sha256=digest(BOOK),source=digest(TARGET),
        originalBook=digest(PRIOR),seed=SEED,draws=DRAWS,results={},
        method="Super JEPAfish against Fixed window. Scores, records and colors refer to Super. "
               "Paired differences are Super minus Fixed. Both colors of an opening stay together "
               "in each 95% bootstrap. Combined estimates resample the original 50 and fresh 200 "
               "openings separately. The two limits share openings. No pooled rating across limits. "
               "Clock and parallel load can vary. Wall ms include engine communication. Original "
               "matches only stored pair wall totals, so their per-color wall splits and combined "
               "splits are unavailable. timeMs is mean UCI time, and ms is mean elapsed wall time.")
    for kind,test in ORIGINAL.items():
        fresh,added=match(kind,args.check)
        assert not {r["opening"] for r in added}.intersection(r["opening"] for r in previous[kind])
        result["results"][kind] = dict(originalId=test,confirmationId=fresh,
            original=bootstrap([previous[kind]],np.random.default_rng(SEED)),
            confirmation=bootstrap([added],np.random.default_rng(SEED)),
            combined=bootstrap([previous[kind],added],np.random.default_rng(SEED)))
        if len(result["results"])==2:
            result["complete"]=True
        if not args.check:
            if OUT.exists() and read(OUT).get("complete"):
                continue
            arena.snapshot(OUT,result)
    assert read(OUT)==result
    print("Verified",OUT,flush=True)


if __name__ == "__main__":
    main()
