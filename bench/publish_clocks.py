"""Rebuild both public leaderboard snapshots, CSVs and rating intervals offline.

python bench/publish_clocks.py uses only the public research checkout and NumPy.
The optional --collect step requires the verified private match manifests.
"""
import argparse
from collections import Counter
import csv
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from rr_ratings import centered

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "public" / "arena384"
DATA = ROOT / "public" / "study-data"
RUN = ROOT / "runs" / "arena-ltc-250"
INPUT = DATA / "clock-pairs.json"
FISH, BENCH = "Super JEPAfish", "Classic Benchmark NNUE"
SOURCE = "https://computer-chess-index.github.io/cci/CCIRatings2.html"
# CCI E1, 21 December 2026. Same five single-thread release matches at both clocks.
REFS = {
    "Stockfish 19": [3640, 3536], "PlentyChess 8": [3602, 3401],
    "Reckless 0.9.0": [3613, 3457], "Berserk 14": [3567, 3352],
    "Koivisto 9": [3406, 3209],
}
REPS, SEED = 5000, 701


def read(path):
    return json.loads(path.read_bytes())


def save(path, value, pretty=False):
    path.write_text(json.dumps(value, indent=2 if pretty else None, ensure_ascii=False,
                               allow_nan=False, separators=None if pretty else (",", ":")) + "\n",
                    encoding="utf-8", newline="\n")


def collect(speed, *, run=RUN, destination=INPUT, table=None):
    """Only publish pair scores, clock totals and public identifiers."""
    ltc = table if table is not None else read(run/"standings.json")
    assert ltc["final"] and ltc["audited_only"] and ltc["games"] in {7800, 35100}
    assert ltc["tc"] == "60+0.6" and ltc["flag_tolerance_ms"] == 250
    ids = {label(r["name"]): r["name"] for r in speed["rows"]}
    assert len(ids) == len(speed["rows"]) == 27
    starts, scores, long = None, {}, []
    for event, matches in (("speed", speed["matches"]), ("long", ltc["matches"])):
        for m in matches:
            key = str(m["id"])
            assert key not in scores
            root = run if event == "long" else ROOT/"runs"
            t = read(root/f"match-{key}.json")
            assert not t["results"]["error"] and t["results"]["games"] == 100
            if starts is None:
                starts = sorted(t["openings"])
            assert len(set(starts)) == len(starts) == 50 and sorted(t["openings"]) == starts
            turns = sorted(t["pairs"], key=lambda p:p["opening"])
            assert [p["opening"] for p in turns] == starts
            scores[key] = "".join(str(int(2*pts)) for pair in turns for pts in pair["dev_points"])
            if event == "long":
                assert (run/"verified"/(key+".txt")).exists()
                assert t["config"]["tc"] == "60+0.6" and t["config"]["time_margin_ns"] == 250000000
                assert t["results"]["dev"] == m["dev"] and t["results"]["base"] == m["base"]
                delta = t["results"].get("openbench_elo_lower_point_upper", [None]*3)
                long.append(dict(id=m["id"], dev=ids[m["dev"]],
                                 base=ids[m["base"]], w=m["wins"], d=m["draws"],
                                 l=m["losses"], scorePct=m["score_pct"], dev_stats=m["dev_stats"],
                                 base_stats=m["base_stats"], bounds=delta))
            else:
                assert m["verified"]
    save(destination, dict(openings=starts, legend="100 digits per test, two per opening in listed order, from the first engine's perspective. 2 win, 1 draw, 0 loss.",
                     scores=scores, long=long, originalLongMean=ltc["scale_mean"]))


def stats(parts, name, plies):
    def total(k):
        return sum(s[k] for s in parts) if all(k in s for s in parts) else None
    n, ns, nodes, depths = map(total, ("moves","wall_ns","nodes","depth_count"))
    return dict(moves=n, ms=round(ns/n/1e6,3), wallNS=ns, wall=round(ns/1e9,6),
                nodes=round(nodes/n,2) if nodes is not None else None,
                nps=round(nodes/ns*1e9) if nodes is not None else None,
                plies=round(plies,2), depth=round(total("depth_sum")/depths,2) if depths else None,
                flags=total("flags"), seldepth=None, horizon=4 if name==FISH else None,
                forecasts=1 if name==FISH else None, acpl=None, acplComplete=False,
                n=0, judgedGames=0, bestPct=None, medianCp=None, acplCI=None,
                ge50Pct=None, ge100Pct=None, ge200Pct=None)


def primary(source, original):
    roster = {r["name"]:r for r in original["rows"]}
    count = {78: 13, 153: 18, 171: 19, 351: 27}[len(source["long"])]
    per_player = (count - 1) * 100
    matches, rows, totals, outcomes = [], [], {}, {}
    for m in source["long"]:
        a, b = m["dev"], m["base"]
        low, delta, high = m["bounds"]
        match = {k: m[k] for k in ("id","dev","base","w","d","l","scorePct")}
        match.update(origin="long", games=100, verified=True, tc="60+0.6", jobs=8, book="final50.txt",
                     acplComplete=False, delta=delta,lo=low,hi=high)
        plies = (m["dev_stats"]["moves"] + m["base_stats"]["moves"])/100
        # Retain average full game length, including the book moves.
        plies += source["bookPlies"]
        for side, name, w, l in (("dev",a,m["w"],m["l"]),("base",b,m["l"],m["w"])):
            s = m[side+"_stats"]
            match[side+"Stats"] = stats([s], name, plies)
            totals.setdefault(name,[]).append(s)
            outcomes.setdefault(name,Counter()).update(w=w,d=m["d"],l=l,plies=plies)
        matches.append(match)
    for name, record in outcomes.items():
        metadata = {k:v for k,v in roster[name].items() if k in (
            "name","parameters","weightMB","mb","peakMiB","group","source","notes","engineBytes","arenaPackageMB")}
        w,d,l = [record[k] for k in "wdl"]
        assert w+d+l == per_player
        rows.append(dict(**metadata, origin="long", games=per_player,w=w,d=d,l=l,
                         scorePct=round(100*(w+d/2)/per_player,2),
                         **stats(totals[name],name,record["plies"]/(count-1))))
    assert len(rows)==count and len(matches)==count*(count-1)//2
    games = 100*len(matches)
    flags = sum(row["flags"] for row in rows)
    flag_text = f"{flags:,} games ended on time." if flags else "No time forfeits occurred."
    hardware = ("Leela, LeWM-Chess and ChessJEPA Difference ran on CPU." if count >= 18 else "Leela ran on CPU.")
    return dict(schema=1, rows=rows, matches=matches, final=True, poolComplete=True, dashboardComplete=True,
                acplComplete=False, provisional=False, missing=[], training=[], calibrations=[], pilotRatings=[],
                counts=dict(games=games,pairings=len(matches),expectedGames=games,expectedPairings=len(matches),calibrationGames=0,
                            gamesPerPlayerAtCompletion=per_player,judgedGames=0,sampledDecisions=0,flags=flags),
                poolGaps={}, directMatches={}, flagToleranceMs=250, flags=flags, tc="60+0.6",
                methods=dict(schedule=f"60 seconds per side plus 600 ms after each accepted move. The full elapsed time counts. A 250 ms overrun triggers a flag. {flag_text} Ten shared AMD hosts ran up to eight games each, with one thread and 16 MiB hash per player where supported. {hardware}"))


def evaluate(event, field, source, draws, *, data=DATA, output=OUTPUT):
    speed = event == "speed"
    players = [r["name"] for r in field["rows"]]
    allpairs = {frozenset(k) for k in combinations(players,2)}
    by_opening = np.zeros((50, len(players)))
    actual, results = {}, {}
    for m in field["matches"]:
        a,b = m["dev"],m["base"]
        allpairs.remove(frozenset((a,b)))
        s = source["scores"][str(m["id"])]
        assert len(s)==100 and [s.count(v) for v in "210"] == [m[k] for k in "wdl"]
        for name, rev in ((a,False),(b,True)):
            actual.setdefault(name,Counter()).update(w=m["l" if rev else "w"],d=m["d"],l=m["w" if rev else "l"])
        pts = np.fromiter(map(int,s),float).reshape(50,2).sum(axis=1)/2
        by_opening[:,players.index(a)] += pts
        by_opening[:,players.index(b)] += 2-pts
        if FISH in (a,b):
            results[b if FISH==a else a] = (m, pts if FISH==a else 2-pts)
    assert not allpairs
    samples = draws @ by_opening
    raw = np.vstack([centered(samples[i:i+200],100) for i in range(0,len(samples),200)])
    # Preserve the old 27-player archive. Each published speed pool uses
    # the limited Stockfish entry as a provisional local reference.
    provisional_speed = speed and len(players)!=27
    references = {"Stockfish 19 (2400)":2400} if provisional_speed else {n:v[int(speed)] for n,v in REFS.items()}
    anchor_col = [players.index(n) for n in references]
    target = np.mean(list(references.values()),axis=0)
    aligned = raw + (target-raw[:,anchor_col].mean(axis=1))[:,None]
    np.testing.assert_allclose(aligned[:,anchor_col].mean(axis=1),np.broadcast_to(target,len(raw)))
    lookup = {row["name"]:row for row in field["rows"]}
    for n, row in lookup.items():
        assert [row[k] for k in "wdl"]==[actual[n][k] for k in "wdl"]
        i = players.index(n)
        row["localElo"] = row["elo"] if speed and len(players)==27 else round(float(raw[0,i]+source["originalLongMean"]),2)
        point, low, high = summarize(aligned[:,i])
        row.update(elo=round(point),eloLo=round(low),eloHi=round(high),estimate=point,openingCI=[low,high])
    field["rows"].sort(key=lambda r:-r["estimate"])
    for i,row in enumerate(field["rows"],1):
        row["rank"]=i
    if FISH not in players:
        return field
    diff, low, high = summarize(aligned[:,players.index(FISH)]-aligned[:,players.index(BENCH)])
    field["poolGaps"]["superVsRegularBenchmark"]=dict(dev=FISH,base=BENCH,delta=diff,lo=low,hi=high,resamples=REPS)
    field["directMatches"]["superVsRegularBenchmark"] = results[BENCH][0]
    anchors = [dict(name=n,elo=v,localElo=lookup[n]["localElo"]) for n,v in references.items()]
    note = ("A flexible 20 ms move target differs from the CCI short clock. This is a rough speed proxy."
            if speed else "The Arena matches the CCI long clock. Hardware, openings and opponents differ.")
    field.update(event=event,calibration=dict(source="CCI E1 STC" if speed else "CCI E1 LTC",url=SOURCE,
                 date="2026-12-21",anchors=anchors,clock="20 ms target" if speed else "60 + 0.6",
                 referenceClock="8 + 0.08" if speed else "60 + 0.6",
                 offset=round(float(np.mean([a["elo"]-a["localElo"] for a in anchors])),2),
                 note=note,proxy=speed))
    field["methods"].update(repetitions=REPS,seed=SEED,confidence=.95,
        pool="Balanced Bradley–Terry fit with one virtual draw per player.",
        calibration="The five common releases have the same mean rating here as in the Computer Chess Index. "+note,
        bootstrap="Each of 5,000 resamples keeps both colors of each opening together across all pairings and recomputes the offset. The 95% intervals omit reference-list and hardware uncertainty.")
    if provisional_speed:
        note = ("All Speed Chess Elo ratings are provisional. A flexible 20 ms per move is not a standard CCI time control. "
                "Each fit assigns 2,400 to Stockfish 19 at its 2,400 setting. This is a convention, not an independent rating.")
        field["calibration"] = dict(source="Provisional local Elo", clock="20 ms target", anchors=anchors,
                                    referenceClock="20 ms target", note=note, proxy=True, provisional=True,
                                    offset=round(2400-anchors[0]["localElo"],2))
        field["methods"].update(calibration=note, bootstrap="5,000 opening-pair resamples keep the Stockfish 19 (2400) reference fixed. Intervals exclude anchor uncertainty.")
    if speed:
        for k in ("levels","pending"):field["methods"].pop(k,None)
        field["calibrations"]=[]
        field["independentCalibration"]={}
        field["counts"]["calibrationGames"]=0
        field["counts"]["newCalibrations"]=0
    metrics = ("games","w","d","l","scorePct","ms","depth","nodes","nps","flags")
    export = []
    for row in field["rows"]:
        name=row["name"]
        export.append(dict(rank=row["rank"],engine=label(name),rating_basis=field["calibration"]["source"],
                    estimate=row["estimate"],opening_lo95=row["openingCI"][0],opening_hi95=row["openingCI"][1],
                    reference_elo=references.get(name),
                    **{k:row.get(k) for k in metrics},parameters=row["parameters"],mb=row["mb"],acpl=row.get("acpl")))
    opponents = []
    for row in field["rows"]:
        name=row["name"]
        if name==FISH:continue
        m, pts=results[name]
        score,lo,hi=summarize(draws@pts)
        dev=m["dev"]==FISH
        opponents.append(dict(opponent=label(name),estimated_elo=row["estimate"],wins=m["w" if dev else "l"],
                  draws=m["d"],losses=m["l" if dev else "w"],score_pct=score,lo95=lo,hi95=hi,
                  game_list="https://jepafish.com/?games="+str(m["id"])))
    for suffix, items in (("field",export),("opponents",opponents)):
        with (data/f"{event}-{suffix}.csv").open("w", newline="",encoding="utf8") as fp:
            writer=csv.DictWriter(fp,fieldnames=items[0].keys())
            writer.writeheader()
            writer.writerows(items)
    save(output/("field.json" if speed else "long-field.json"),field)
    hero=lookup[FISH]
    print(event,hero["estimate"],hero["openingCI"],"gap",diff,low,high)
    summary = dict(elo=hero["elo"],rank=hero["rank"],games=field["counts"]["games"],players=len(players),
                   stockfish2400=True,engineBytes=hero["engineBytes"],ratings={r["name"]:r["elo"] for r in field["rows"]})
    if not speed:
        # Deep links into the 20 ms archive and newer games can have interleaved IDs.
        ids = sorted(m["id"] for m in field["matches"] if m["verified"])
        assert len(set(ids)) == len(ids) == field["counts"]["pairings"]
        summary.update(matchIds=ids, flags=field["flags"])
    return summary


def summarize(v):
    q=np.quantile(v[1:],[.025,.975],method="inverted_cdf")
    return [round(float(x),2) for x in (v[0],*q)]


LABELS = read(ROOT/"arena-names.json")
def label(n):
    return LABELS.get(n,n)


def speed_pool(original, included):
    """Pool only retained speed matches. Use sampled decisions to weight ACPL."""
    matches = [m for m in original["matches"] if {m["dev"],m["base"]} <= included]
    rows = []
    for old in original["rows"]:
        name = old["name"]
        if name not in included:
            continue
        legs = [(m, "dev" if m["dev"] == name else "base") for m in matches if name in (m["dev"],m["base"])]
        assert len(legs)==len(included)-1
        parts = [m[side+"Stats"] for m,side in legs]
        def average(key, weight="moves"):
            pairs = [(p[key], p[weight] if weight else 1) for p in parts if p.get(key) is not None]
            n = sum(w for _,w in pairs)
            return round(sum(x*w for x,w in pairs)/n, 3) if n else None
        def total(key):
            return sum(p[key] for p in parts)
        w,d,l = (sum(m[key if side=="dev" else {"w":"l","d":"d","l":"w"}[key]] for m,side in legs) for key in "wdl")
        n,ns=total("moves"),total("wallNS")
        mean_nodes=average("nodes")
        rows.append(dict(old,games=w+d+l,w=w,d=d,l=l,scorePct=round(100*(w+d/2)/(w+d+l),2),
                         ms=round(ns/n/1e6,3),wallNS=ns,wall=ns/1e9,moves=n,plies=average("plies",None),
                         n=total("n"),judgedGames=total("judgedGames"),medianCp=None,acplCI=None,
                         nps=round(mean_nodes*n*1e9/ns) if mean_nodes is not None else None,
                         **{k:average(k) for k in ("depth","seldepth","nodes","horizon","forecasts")},
                         **{k:average(k,"n") for k in ("acpl","bestPct","ge50Pct","ge100Pct","ge200Pct")}))
    games=100*len(matches)
    counts=dict(games=games,expectedGames=games,pairings=len(matches),expectedPairings=len(matches),
                gamesPerPlayerAtCompletion=100*(len(rows)-1),judgedGames=games,judgedPairings=len(matches),
                sampledDecisions=sum(r["n"] for r in rows),calibrationGames=0)
    return dict(schema=1,rows=rows,matches=matches,counts=counts,final=True,poolComplete=True,
                dashboardComplete=True,acplComplete=True,provisional=False,missing=[],training=[],
                calibrations=[],pilotRatings=[],poolGaps={},directMatches={},methods=dict(schedule="Flexible 20 ms per move."))


def comparison(source, original, draws, event="long"):
    """Refit only external entries and the two primary engines, using audited pairs."""
    keep = {r["name"] for r in original["rows"] if r["group"]=="External"} | {FISH,BENCH,"LeWM-Chess"}
    prefix = "rated" if event=="long" else "rated-speed"
    def fit(included, **options):
        subset = dict(source,long=[m for m in source["long"] if {m["dev"],m["base"]} <= included])
        field = primary(subset,original) if event=="long" else speed_pool(original,included)
        return evaluate(event,field,subset,draws,**options)
    assert len(keep)==19
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as temp:
        stage = Path(temp)
        summary = fit(keep,data=stage,output=stage)
        for f in stage.iterdir():
            target = OUTPUT if f.suffix==".json" else DATA
            (target/(prefix+"-field.json" if f.suffix==".json" else f.name.replace(event+"-",prefix+"-"))).write_bytes(f.read_bytes())
    external = keep - {FISH,BENCH}
    rated = read(OUTPUT/(prefix+"-field.json"))
    rated["variants"] = []
    rated["variantMatches"] = []
    summary["variantRatings"] = {}
    for group in [
        {"JEPAfish 384 (1M)", "Benchmark NNUE 384 (1M)"},
        {"Blind JEPAfish", "Blind Benchmark NNUE"},
        {"Super Blind JEPAfish"}, {"Searchless JEPAfish"}, {"Oracle JEPAfish"}, {"Classical Benchmark"}
    ]:
        # Refit the entire induced round robin, including the 136 external pairings.
        included = external | group
        fitted = fit(included)
        for row in fitted["rows"]:
            if row["name"] in group:
                row["counterpart"] = next(iter(group-{row["name"]}),None)
                row["supplemental"] = True
                rated["variants"].append(row)
                summary["variantRatings"][row["name"]] = row["elo"]
        rated["variantMatches"].extend(m for m in fitted["matches"] if {m["dev"],m["base"]} & group)
    assert len(rated["variants"]) == 8 and len(rated["variantMatches"]) == 138
    save(OUTPUT/(prefix+"-field.json"),rated)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect",action="store_true")
    args=parser.parse_args()
    speed=read(OUTPUT/"original-field.json")
    if args.collect: collect(speed)
    source=read(INPUT)
    assert len(source["scores"])==len(speed["matches"])+len(source["long"])
    # Every opening occurs twice per pairing. Count the moves already on the board.
    book = [line for line in (ROOT/"bench/final50.txt").read_text(encoding="utf8").splitlines()
            if line.strip() and not line.startswith("#")]
    assert sorted(s.split("|")[0].strip() for s in book)==source["openings"]
    source["bookPlies"]=np.mean([len(s.split("|")[-1].split()) for s in book])
    sampled=np.random.default_rng(SEED).integers(50,size=(REPS,50))
    draws=np.zeros((REPS+1,50))
    draws[0]=1
    np.add.at(draws,(np.arange(1,REPS+1)[:,None],sampled),1)
    first=evaluate("long",primary(source,speed),source,draws)
    if len(source["long"]) == 351:
        first["rated"] = comparison(source,speed,draws)
    first["speed"]=evaluate("speed",speed,source,draws)
    if "rated" in first:
        first["ratedSpeed"]=comparison(source,read(OUTPUT/"original-field.json"),draws,"speed")
    save(ROOT/"arena-summary.json",first,True)


if __name__=="__main__":
    main()
