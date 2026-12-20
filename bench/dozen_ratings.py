"""Read-only match analysis for the 20-player 384 extension.

Run from the project root with .venv/Scripts/python.exe -B bench/dozen_ratings.py
to update runs/dozen-arena/ratings.json. Add --final to require all 45 new legs
or --check to verify an existing snapshot without writing it. The historical
18-player event must reproduce championship.json exactly. No engines are run.

rows and matches exclude strength-limited calibration games. Rows expose observed
W/D/L while the schedule is incomplete. The enlarged pool Elo and rank appear
only after 37 new tournament legs. independentCalibration contains separate
[estimate, lower95, upper95] arrays after all four levels for that player.
poolGap, ladderGap, pairedField and direct384 compare 1M minus 48k on different
evidence. historical preserves the original ratings and labels the previous
JEPAfish entry Classic JEPAfish. All JSON nulls denote unavailable quantities.
"""
import argparse
from collections import Counter
from itertools import chain, combinations
import json
import os

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

# Import the Arena first so expanded loads the million-game field including ChessDux.
import dozen_arena as arena
from dozen_arena import ROOT, OUT, SMALL, BIG, CLASSIC, CONTROL, FIELD, LADDER
import expanded
import numpy as np
from rr_ratings import centered, estimate
from strength import fit

DEST = OUT / "ratings.json"
OLD = [CLASSIC, CONTROL, *FIELD]
ALL = [*OLD, SMALL, BIG]
ANCHORS = (CLASSIC, CONTROL)
NEW = (BIG, SMALL)
REPS = 5000
SEED = 701
LADDER_NAMES = [*ANCHORS, SMALL, BIG]


def renamed(name):
    return CLASSIC if name == expanded.FISH else name


def key_of(trial):
    r = trial["results"]
    return renamed(r["dev"]), renamed(r["base"])


def check_trial(trial, order):
    """Verify pairs, outcomes, match settings and the common-opening convention."""
    key = key_of(trial)
    c, r, pairs = trial["config"], trial["results"], trial["pairs"]
    assert not r["error"] and c["games"] == r["games"] == 100
    assert c["tc"] == c["base_tc"] == r["tc"] == "MT=20"
    assert c["no_adjudication"] and c["max_plies"] == 300 and c["hash"] == 16
    assert [c[k+"_label"] for k in ("dev","base")] == [r["dev"], r["base"]]
    assert len(pairs) == len(set(trial["openings"])) == 50
    assert [p["opening"] for p in pairs] == trial["openings"]
    assert all(len(p["dev_points"]) == 2 for p in pairs)
    counts = Counter(x for p in pairs for x in p["dev_points"])
    assert set(counts) <= {0, .5, 1}
    assert [counts[1],counts[.5],counts[0]] == [r["wins"],r["draws"],r["losses"]]
    hist = Counter(int(2*sum(p["dev_points"])) for p in pairs)
    assert [hist[i] for i in range(5)] == r["penta"]
    if key == ANCHORS:
        assert c["book"] == "retest100.txt" and c["seed"] == 903
        assert set(order).isdisjoint(trial["openings"])
    else:
        assert c["book"] == "final50.txt" and c["seed"] == SEED
        assert sorted(trial["openings"]) == order
    assert trial["sha256"]["book"] == arena.digest("bench/"+c["book"])
    if key[1] in LADDER:
        assert c["base_config"]["UCI_LimitStrength"] is True
        assert int(c["base_config"]["UCI_Elo"]) == LADDER[key[1]]


def original():
    published = arena.read_manifest(ROOT / "championship.json")
    assert published["final"] and published["trainingGames"] == 1_000_000
    assert published["counts"]["games"] == 15300 and published["counts"]["calibrationGames"] == 800
    assert [renamed(r["name"]) for r in published["rows"]] == OLD and len(OLD) == 18
    ids = {v["id"]:v for field in ("matches","benchmarkMatches","rivalMatches","calibrations")
           for v in published[field]}
    assert len(ids) == 161 and expanded.STUDY == "million"
    trials = {}
    for test,trial in chain(expanded.matches(),expanded.rival_matches()):
        if test not in ids:
            continue
        key = key_of(trial)
        assert key not in trials
        r, ref = trial["results"], ids[test]
        assert key == (renamed(ref["dev"]),renamed(ref["name"]))
        assert [r["wins"],r["draws"],r["losses"]] == [ref["w"],ref["d"],ref["l"]]
        trials[key] = trial
    expected = set(combinations(OLD,2)) | {(n,k) for n in ANCHORS for k in LADDER}
    assert trials.keys() == expected and {t["results"]["id"] for t in trials.values()} == set(ids)
    order = sorted(trials[CLASSIC,"Stockfish 19"]["openings"])
    for trial in trials.values():
        check_trial(trial,order)
    gap = {}
    ratings = estimate(trials,OLD,LADDER,ANCHORS,repetitions=REPS,paired_gap=gap)
    rows = standings(trials,OLD,ratings)
    for ref in published["rows"]:
        k = renamed(ref["name"])
        actual = next(r for r in rows if r["name"] == k)
        assert all(actual[j] == ref[j] for j in ("elo","eloLo","eloHi","w","d","l","games","rank")), k
    history = dict(source="championship.json",reproduced=True,originalName=expanded.FISH,
                   displayedAs=CLASSIC,rows=rows,counts=published["counts"],poolGap=gap,
                   independentCalibration={renamed(k):vals for k,vals in published["independentCalibration"].items()})
    return trials,history,order


def points(trial):
    return np.array([sum(p["dev_points"]) for p in sorted(trial["pairs"],key=lambda p:p["opening"])],float)


def draws():
    # Same two independent opening samples and RNG sequence as rr_ratings.estimate.
    rng = np.random.default_rng(SEED)
    def sample():
        return np.vstack([np.ones(50),rng.multinomial(50,np.full(50,.02),REPS)])
    return sample(),sample()


def rounded(x,digits=2):
    if not np.isfinite(x):
        return None
    return round(float(x),digits) if digits else round(float(x))


def triple(series,digits=2):
    # Never replace a sweep with an arbitrary finite Elo difference.
    if np.isnan(series).any():
        return [rounded(series[0],digits),None,None]
    lo,hi = np.quantile(series[1:],[.025,.975],method="inverted_cdf")
    return [rounded(x,digits) for x in (series[0],lo,hi)]


def contrast(series,players=NEW):
    delta,lo,hi = triple(series)
    return dict(dev=players[0],base=players[1],delta=delta,lo=lo,hi=hi,resamples=REPS)


def ladders(trials):
    # The published standalone ladder uses uniform integers. Fit both members of
    # every opening pair and all four UCI levels together in every resample.
    order = np.random.default_rng(SEED).integers(50,size=(REPS,50))
    ratings, samples = {}, {}
    levels = np.array(list(LADDER.values()))
    for name in LADDER_NAMES:
        if not all((name,k) in trials for k in LADDER):
            ratings[name] = None
            continue
        matrix = np.column_stack([points(trials[name,k]) for k in LADDER])
        sums = np.r_[matrix.sum(),matrix[order].sum((1,2))]
        samples[name] = fit(levels,sums,np.full((REPS+1,len(levels)),100))
        ratings[name] = triple(samples[name],0)
    delta = None
    if all(n in samples for n in NEW):
        with np.errstate(invalid="ignore"):
            delta = contrast(samples[BIG]-samples[SMALL])
    return ratings,delta


def balanced(trials,names,common,separate,ratings):
    """Recreate the estimator's joint draws for an arbitrary within-pool comparison.

    rr_ratings reserves its built-in contrast for the two anchors. A shared Elo
    offset cancels in the new models' difference. Verify the full rating vector
    and both interval endpoints against the authoritative result.
    """
    shared,extra = np.zeros((2,50,len(names)))
    for (a,b),t in trials.items():
        if b in LADDER:
            continue
        scores = points(t)
        m = extra if (a,b) == ANCHORS else shared
        m[:,names.index(a)] += scores
        m[:,names.index(b)] += 2-scores
    p = common@shared + separate@extra
    raw = np.concatenate([centered(p[i:i+200],100) for i in range(0,len(p),200)])
    levels = np.array(list(LADDER.values()))
    games = np.full((len(p),len(levels)),100)
    independent = [fit(levels,common@sum(points(trials[a,k]) for k in LADDER),games) for a in ANCHORS]
    shift = np.mean(independent,axis=0) - raw[:,[names.index(n) for n in ANCHORS]].mean(1)
    for i,name in enumerate(names):
        assert triple(raw[:,i]+shift,0) == ratings[name], name
    return raw


def standings(trials,names,ratings):
    observed = {n:Counter() for n in names}
    for (a,b),t in trials.items():
        if b in LADDER:
            continue
        r = t["results"]
        w,d,l = r["wins"],r["draws"],r["losses"]
        observed[a].update(w=w,d=d,l=l)
        observed[b].update(w=l,d=d,l=w)
    sort = sorted(names,key=lambda n:(-ratings[n][0],n)) if ratings else names
    rows = []
    for i,n in enumerate(sort,1):
        c = observed[n]
        games = sum(c.values())
        if ratings:
            assert games == 100*(len(names)-1)
        elo,lo,hi = ratings.get(n,[None]*3)
        rows.append(dict(name=n,origin="historical" if n in OLD else "new",games=games,
                         w=c["w"],d=c["d"],l=c["l"],
                         scorePct=round(100*(c["w"]+.5*c["d"])/games,2) if games else None,
                         elo=elo,eloLo=lo,eloHi=hi,rank=i if ratings else None))
    assert sum(r["w"] for r in rows) == sum(r["l"] for r in rows)
    return rows


def leg(pair,t):
    r=t["results"]
    lo,delta,hi = r.get("openbench_elo_lower_point_upper") or [None]*3
    historical=pair[0] in OLD and (pair[1] in OLD or pair[1] in LADDER)
    return dict(id=r["id"],dev=pair[0],base=pair[1],origin="historical" if historical else "new",
                games=100,w=r["wins"],d=r["draws"],l=r["losses"],scorePct=r["wins"]+.5*r["draws"],
                delta=delta,lo=lo,hi=hi,book=t["config"]["book"],jobs=t["config"]["jobs"])


def direct(trials,common,players=NEW):
    key=players if players in trials else players[::-1]
    if key not in trials:
        return None
    t=trials[key]
    report=leg(key,t)
    scores=points(t)
    if players!=key:
        scores=2-scores
        report.update(dev=players[0],base=players[1],w=report["l"],l=report["w"],
                      scorePct=100-report["scorePct"])
        if report["delta"] is not None:
            report.update(delta=-report["delta"],lo=-report["hi"],hi=-report["lo"])
    fraction=common@scores/100
    with np.errstate(divide="ignore"):
        elo=400*np.log10(fraction/(1-fraction))
    return dict(report,bootstrapScorePct=triple(100*fraction),bootstrapElo=contrast(elo,players))


def paired_field(trials,common,players=NEW):
    """Only rates on exactly the same original opponents are comparable."""
    if not all((n,rival) in trials or (rival,n) in trials for n in players for rival in OLD):
        return None
    def score(n,r):
        return points(trials[n,r]) if (n,r) in trials else 2-points(trials[r,n])
    a,b = [common@sum(score(n,r) for r in OLD)/len(OLD) for n in players]
    delta,lo,hi = triple(a-b)
    return dict(dev=players[0],base=players[1],opponents=len(OLD),gamesPerEngine=100*len(OLD),
                devScorePct=rounded(a[0]),baseScorePct=rounded(b[0]),
                deltaPp=delta,loPp=lo,hiPp=hi,resamples=REPS)


def build():
    trials,history,order = original()
    schedules = [(arena.NAMES[tag],base) for tag in arena.NAMES for base in arena.pairs(tag)]
    assert len(schedules) == len(set(schedules)) == 45
    for t in arena.completed():
        key = key_of(t)
        assert key in schedules and key not in trials
        check_trial(t,order)
        trials[key]=t
    for name in NEW:
        if any(name in key for key in trials):
            arena.check_weights(name)
    assert len({v["results"]["id"] for v in trials.values()}) == len(trials)
    missing = [dict(dev=a,base=b,calibration=b in LADDER) for a,b in schedules if (a,b) not in trials]
    matches,calibrations = [],[]
    for key,t in sorted(trials.items(),key=lambda item:item[1]["results"]["id"]):
        (calibrations if key[1] in LADDER else matches).append(leg(key,t))
    pool_ready = len(matches)==190
    ladder,ladder_gap = ladders(trials)
    for n in ANCHORS:
        assert ladder[n]==history["independentCalibration"][n]
    common,separate = draws()
    ratings,gap = {},None
    if pool_ready:
        assert {frozenset(k) for k in trials if k[1] not in LADDER} == {frozenset(k) for k in combinations(ALL,2)}
        # The additional calibration legs are deliberately excluded from the offset.
        anchored = {k:v for k,v in trials.items() if k[1] not in LADDER or k[0] in ANCHORS}
        ratings=estimate(anchored,ALL,LADDER,ANCHORS,repetitions=REPS)
        raw=balanced(anchored,ALL,common,separate,ratings)
        gap=contrast(raw[:,ALL.index(BIG)]-raw[:,ALL.index(SMALL)])
    counts=dict(games=100*len(matches),pairings=len(matches),expectedPairings=190,
                historicalPairings=153,newPairings=len(matches)-153,expectedNewPairings=37,
                calibrationGames=100*len(calibrations),historicalCalibrations=8,
                newCalibrations=len(calibrations)-8,expectedNewCalibrations=8,
                completedNewLegs=len(trials)-161,expectedNewLegs=45)
    assert len(missing)+counts["completedNewLegs"]==45
    return dict(schema=1,final=not missing,poolComplete=pool_ready,counts=counts,
                historical=history,rows=standings(trials,ALL,ratings),matches=matches,
                calibrations=calibrations,independentCalibration=ladder,
                direct384=direct(trials,common),poolGap=gap,ladderGap=ladder_gap,
                pairedField=paired_field(trials,common),missing=missing,
                methods=dict(repetitions=REPS,seed=SEED,confidence=.95,levels=LADDER,
                  pool="The 20-player Bradley–Terry fit uses one virtual draw per player spread over opponents. The mean of Classic JEPAfish and Benchmark NNUE stays anchored to their original Stockfish 19 ladder fits. All 20 pool ratings are refitted. Historical rows preserve the verified 18-player event.",
                  schedule="Each leg uses 100 games with reversed colors at 20 ms per move. All new legs use final50. Only the historical Classic versus Benchmark match uses the disjoint retest100 book. Wall-clock load and concurrency can vary between runs.",
                  bootstrap="Each sample resamples 50 whole opening pairs, sharing draws across all players on one book. The retest100 book receives independent draws. Pool ratings and gaps use the original multinomial sampler. Standalone ladders use the published uniform-index sampler. Intervals are percentile bounds and reflect opening uncertainty.",
                  calibration="independentCalibration gives [Elo, lower95, upper95] from one 400-game ladder per player. These are fixed-slope estimates against four limited Stockfish 19 settings, separate from pool standings. The two new ladders never change the pool anchor. All ratings are local estimates.",
                  gaps="poolGap and ladderGap measure 1M minus 48k Elo using paired bootstrap draws. pairedField compares percentage points against the same 18 original players. direct384 gives the actual match with OpenBench delta, lo and hi plus paired bootstrap intervals for score and Elo. Every match is oriented to dev.",
                  pending="Only verified completed legs enter the snapshot. Missing estimates and unbounded Elo endpoints are null. Rows are unbalanced until poolComplete. A standalone ladder estimate is available after all four levels for that player. final also requires all new calibration games."))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run without optimization to enable data checks")
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--final",action="store_true",help="require every new match and calibration")
    parser.add_argument("--check",action="store_true",help="compare existing ratings.json without writing")
    opts=parser.parse_args()
    result=build()
    if opts.final and not result["final"]:
        parser.error(f"{len(result['missing'])} new legs are still pending")
    data=(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf8")
    if opts.check:
        if DEST.read_bytes()!=data:
            raise ValueError("Snapshot differs from the currently completed matches")
    else:
        DEST.parent.mkdir(parents=True,exist_ok=True)
        temp=DEST.with_suffix(".json.tmp")
        temp.write_bytes(data)
        temp.replace(DEST)
    print("Reproduced 18 historical standings and intervals")
    print(result["counts"])
    print("Ladders",result["independentCalibration"])
    print("Pool gap",result["poolGap"])
