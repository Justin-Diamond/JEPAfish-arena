"""Balanced OpenBench extension for five new million-game players.

Use .venv/Scripts/python.exe -B bench/four_ratings.py to update the provisional
snapshot in runs/four-arena/ratings.json. Add --final to require a complete
23-player tournament. Add --check to compare a snapshot without replacing it.

The original 18-player event and its two calibration anchors are preserved.
The default includes the 100 new legs returned by four_arena.completed().
build(extend=True) fits the active roster separately on its retained games.
The only scale reference there is the current JEPAfish's independent ladder.
A pairing can enter the fit only once.
The earlier 48k pilot never enters its standings or calibration. New ladder
games for the 1M JEPAfish model are separate from the round robin.

rows contain played records and anchored ratings for connected players.
provisional is true until every round-robin leg has been played.
poolGaps use paired Elo fits, directMatches contain actual head-to-head results,
and pairedField compares scores in percentage points on the original 18 players.
All gaps are oriented dev minus base. historical preserves the original scale.
"""
import argparse
from itertools import combinations
import json

from dozen_ratings import (
    ROOT, OLD, ANCHORS, BIG, SMALL, CONTROL, LADDER, REPS, SEED, arena,
    balanced, check_trial, contrast, direct, draws, estimate, key_of,
    ladders, leg, original, paired_field, points, standings, triple,
)
import numpy as np
from rr_ratings import FACTOR
from strength import fit

DEST=ROOT/"runs/four-arena/ratings.json"
CLASSIC_BENCHMARK="Classic Benchmark NNUE"
STANDARD="Benchmark NNUE 384 (1M)"
BLIND_JEPA="Blind JEPAfish"
BLIND_STANDARD="Blind Benchmark NNUE"
LARGE="JEPAfish Large"
SUPER="Super JEPAfish"
LEWM="LeWM-Chess"
SUPER_BLIND="Super Blind JEPAfish"
SUPER_BENCHMARK="Super Benchmark NNUE"
CLASSICAL="Classical Benchmark"
SEARCHLESS="Searchless JEPAfish"
ORACLE="Oracle JEPAfish"
RETIRED_RIVALS = frozenset({"Stockfish 16"})
RIVALS=tuple(name for name in arena.FIELD if name not in RETIRED_RIVALS)
ACTIVE_MODELS=(BIG,STANDARD,BLIND_JEPA,BLIND_STANDARD,SUPER,LEWM,SUPER_BLIND,SEARCHLESS,ORACLE,
               CLASSICAL,CONTROL)
LIMITED="Stockfish 19 (2400)"
ACTIVE=RIVALS+ACTIVE_MODELS+(LIMITED,)
CONTRASTS={
    "jepaVsNnue":(BIG,STANDARD),
    "blindJepaVsBlindNnue":(BLIND_JEPA,BLIND_STANDARD),
    "jepaVsBlindJepa":(BIG,BLIND_JEPA),
    "nnueVsBlindNnue":(STANDARD,BLIND_STANDARD),
    "largeVsJepa":(LARGE,BIG),
}
EXTENDED={
    "superVsJepa":(SUPER,BIG),
    "superVsBlind":(SUPER,BLIND_JEPA),
    "superVsNnue":(SUPER,STANDARD),
    "jepaVsLeWM":(BIG,LEWM),
    "superBlindVsBlind":(SUPER_BLIND,BLIND_JEPA),
    "superBlindVsSuper":(SUPER_BLIND,SUPER),
    "superBlindVsJepa":(SUPER_BLIND,BIG),
    "superBlindVsBlindNnue":(SUPER_BLIND,BLIND_STANDARD),
    "superBlindVsNnue":(SUPER_BLIND,STANDARD),
    "jepaVsSearchless":(BIG,SEARCHLESS),
    "jepaVsOracle":(BIG,ORACLE),
    "oracleVsSearchless":(ORACLE,SEARCHLESS),
    "superVsSearchless":(SUPER,SEARCHLESS),
    "superVsOracle":(SUPER,ORACLE),
    "superVsSuperBenchmark":(SUPER,SUPER_BENCHMARK),
    "superBlindVsSuperBenchmark":(SUPER_BLIND,SUPER_BENCHMARK),
    "superBenchmarkVsNnue":(SUPER_BENCHMARK,STANDARD),
    "jepaVsSuperBenchmark":(BIG,SUPER_BENCHMARK),
    "superVsClassical":(SUPER,CLASSICAL),
    "superBenchmarkVsClassical":(SUPER_BENCHMARK,CLASSICAL),
    "jepaVsClassical":(BIG,CLASSICAL),
    "nnueVsClassical":(STANDARD,CLASSICAL),
    "superBlindVsClassical":(SUPER_BLIND,CLASSICAL),
    "superVsRegularBenchmark":(SUPER,CONTROL),
    "regularBenchmarkVsClassical":(CONTROL,CLASSICAL),
    "regularBenchmarkVsTiny":(CONTROL,STANDARD),
    "superBlindVsRegularBenchmark":(SUPER_BLIND,CONTROL),
}

def pool_key(trial):
    # Preserve the original PGNs. These older test labels predate model versioning.
    key=key_of(trial)
    number=trial["results"]["id"]
    return {552:(SUPER,BIG),566:(SEARCHLESS,BIG),606:(ORACLE,BIG),
            307:(OLD[0],LEWM),308:(CONTROL,LEWM)}.get(number,key)

def field_trials():
    """Only scheduled, compatible matches. Skip retired players before reading their trials."""
    import super_field, lewm_field, super_blind_field, policy_field, classical_field
    import larger_benchmark_field
    schedules = (
        (super_field, (BIG, *super_field.SCHEDULE)),
        (lewm_field, lewm_field.SCHEDULE),
        (super_blind_field, (*super_blind_field.PRIOR, *super_blind_field.SCHEDULE)),
    )
    for source, opponents in schedules:
        for opponent in opponents:
            if opponent in ACTIVE and opponent!=CONTROL:
                trial = source.validate(opponent)
                if trial:
                    yield trial
    for trial in policy_field.completed():
        if set(pool_key(trial)) <= set(ACTIVE):
            yield trial
    # This schedule checks the archived binary and checkpoint for every
    # retained pairing, including the separately stored LeWM match.
    for trial in larger_benchmark_field.verified_prior():
        if set(pool_key(trial)) <= set(ACTIVE):
            yield trial
    for source in (classical_field, larger_benchmark_field):
        for trial in source.completed():
            if all(name in ACTIVE for name in pool_key(trial)):
                yield trial
    import stockfish2400_field
    yield from stockfish2400_field.completed()


def display(value):
    """Use the historical key in calculations and its explicit public name in the report."""
    if isinstance(value,dict):
        return {display(k):display(v) for k,v in value.items()}
    if isinstance(value,list):
        return [display(v) for v in value]
    return CLASSIC_BENCHMARK if value==CONTROL else value


def centered_partial(scores,games):
    """Fit the connected graph of played games in batches of bootstrap samples."""
    # Each endpoint distributes half a virtual draw over its observed games.
    # A balanced draw gives exactly one virtual draw per player, as in rr_ratings.
    share=.5/games.sum(axis=1)
    virtual=games*(share[:,None]+share[None,:])
    weights=games+virtual
    targets=scores+.5*virtual.sum(axis=1)
    ratings=np.log(targets/(weights.sum(axis=1)-targets))
    ratings-=ratings.mean(axis=1,keepdims=True)
    idx=np.arange(len(games))
    for _ in range(64):
        prob=1/(1+np.exp(ratings[:,None,:]-ratings[:,:,None]))
        error=targets-(prob*weights).sum(axis=2)
        if np.max(np.abs(error))<1e-7:
            return ratings*FACTOR
        w=weights*prob*(1-prob)
        jacobian=1./len(games)-w
        jacobian[:,idx,idx]+=w.sum(axis=2)
        step=np.linalg.solve(jacobian,error[...,None])[...,0]
        ratings+=step/np.maximum(1,np.abs(step).max(axis=1,keepdims=True)/2)
        ratings-=ratings.mean(axis=1,keepdims=True)
    raise ArithmeticError("Provisional rating fit did not converge")


def provisional_ratings(trials,names,common,separate,gaps=None,contrasts=CONTRASTS,anchors=ANCHORS):
    """Use only the component linked to this tournament's calibration anchors."""
    if not all((a,k) in trials for a in anchors for k in LADDER):
        return {}
    pool={key:t for key,t in trials.items() if key[1] not in LADDER}
    neighbors={name:set() for name in names}
    for a,b in pool:
        neighbors[a].add(b)
        neighbors[b].add(a)
    connected={anchors[0]}
    pending=list(connected)
    while pending:
        new=neighbors[pending.pop()]-connected
        pending.extend(new)
        connected.update(new)
    if not set(anchors) <= connected:
        return {}
    active=[name for name in names if name in connected]
    games=np.zeros((len(active),len(active)))
    shared,extra=np.zeros((2,50,len(active)))
    for (a,b),trial in pool.items():
        if a not in connected:
            continue
        i,j=active.index(a),active.index(b)
        scores=points(trial)
        assert len(scores)==50 and not games[i,j]
        games[i,j]=games[j,i]=2*len(scores)
        matrix=extra if (a,b)==anchors else shared
        matrix[:,i]+=scores
        matrix[:,j]+=2-scores
    observed=common@shared+separate@extra
    raw=np.concatenate([centered_partial(observed[i:i+200],games)
                        for i in range(0,len(observed),200)])
    # Subtract each matched draw before summarizing. Marginal rating
    # intervals share opening and calibration uncertainty.
    if gaps is not None:
        for tag,(a,b) in contrasts.items():
            if a in active and b in active:
                gaps[tag]=contrast(raw[:,active.index(a)]-raw[:,active.index(b)],(a,b))
    levels=np.array(list(LADDER.values()))
    counts=np.full((len(raw),len(levels)),100)
    independent=[fit(levels,common@sum(points(trials[a,k]) for k in LADDER),counts)
                 for a in anchors]
    offset=np.mean(independent,axis=0)-raw[:,[active.index(n) for n in anchors]].mean(1)
    return {name:triple(raw[:,i]+offset,0) for i,name in enumerate(active)}


def active_draws():
    """Keep colors paired and match the independent one-million-game ladder's draws."""
    sampled = np.random.default_rng(SEED).integers(50, size=(REPS, 50))
    weights = np.zeros((REPS + 1, 50))
    weights[0] = 1
    np.add.at(weights, (np.arange(1, REPS + 1)[:, None], sampled), 1)
    return weights


def paired_external(trials, common, players):
    """Comparison against the common external field only, with either game orientation."""
    if not all((n, r) in trials or (r, n) in trials for n in players for r in RIVALS):
        return None

    def score(n, r):
        return points(trials[n, r]) if (n, r) in trials else 2 - points(trials[r, n])

    a, b = [common @ sum(score(n, r) for r in RIVALS) / len(RIVALS) for n in players]
    delta, lo, hi = triple(a - b)
    return dict(dev=players[0], base=players[1], opponents=len(RIVALS), gamesPerEngine=100*len(RIVALS),
                devScorePct=round(float(a[0]), 2), baseScorePct=round(float(b[0]), 2),
                deltaPp=delta, loPp=lo, hiPp=hi, resamples=REPS)


def active_trials():
    """Read the retained roster by schedule, never importing retired results or ratings."""
    import expanded
    from four_arena import SCHEDULE, validate

    rivals = arena.read_manifest(ROOT / "championship.json")["rivalMatches"]
    rivals = [r for r in rivals if {r["dev"],r["name"]} <= set(RIVALS)]
    assert len(rivals) == len(RIVALS) * (len(RIVALS) - 1) // 2
    for ref in rivals:
        trial = arena.read_manifest(ROOT / f"runs/match-{ref['id']}.json")
        expanded.validate_rival(trial)
        result = trial["results"]
        assert result["id"] == ref["id"] and ref["verified"]
        assert key_of(trial) == (ref["dev"], ref["name"])
        assert [result[k] for k in ("wins", "draws", "losses")] == [ref[k] for k in ("w", "d", "l")]
        yield trial
    for pair in SCHEDULE:
        if CONTROL not in pair and all(player in ACTIVE for player in pair):
            trial = validate(pair)
            if trial:
                yield trial
    yield from field_trials()


def active_build():
    """Fit only active games. The four current JEPAfish ladder legs set the offset."""
    assert len(ACTIVE) == len(set(ACTIVE)) and not set(ACTIVE).intersection((OLD[0], LARGE, SMALL))
    expected = list(combinations(ACTIVE, 2))
    comparisons = {k: pair for k, pair in {**CONTRASTS, **EXTENDED}.items() if set(pair) <= set(ACTIVE)}
    trials, seen, order = {}, {}, None
    for level in LADDER:
        match = arena.checked("1m", level)
        assert match and key_of(match) == (BIG, level)
        test = match["results"]["id"]
        stamp = ROOT / f"runs/four-arena/judge/{test}.verified"
        assert stamp.read_bytes().startswith(f"#{test} verified 100 legal games".encode())
        if order is None:
            order = sorted(match["openings"])
        check_trial(match, order)
        trials[BIG, level] = match
    for trial in active_trials():
        pair = pool_key(trial)
        key = frozenset(pair)
        assert len(key) == 2 and key <= set(ACTIVE), pair
        test = trial["results"]["id"]
        if key in seen:
            # A reused leg may also appear in the originating schedule.
            assert seen[key] == test and trials[pair] == trial, (pair, test, seen[key])
            continue
        check_trial(trial, order)
        seen[key] = test
        trials[pair] = trial
    assert len({t["results"]["id"] for t in trials.values()}) == len(trials)
    matches, calibrations = [], []
    for pair, trial in sorted(trials.items(), key=lambda kv: kv[1]["results"]["id"]):
        (calibrations if pair[1] in LADDER else matches).append(leg(pair, trial))
    historical = sum(m["origin"] == "historical" for m in matches)
    retained=(*RIVALS,CONTROL)
    assert historical == len(retained)*(len(retained)-1)//2
    missing = [dict(dev=a, base=b) for a, b in expected if frozenset((a, b)) not in seen]
    assert len(matches) + len(missing) == len(expected)
    common = active_draws()
    gaps = dict.fromkeys(comparisons)
    # The connected-graph solver reduces to the balanced round robin estimator
    # at completion. The same 50 starts are used for every active match.
    values = provisional_ratings(trials, ACTIVE, common, common, gaps, comparisons, anchors=(BIG,))
    independent = ladders(trials)[0][BIG]
    assert values[BIG] == independent
    rows = standings(trials, ACTIVE, {} if missing else values)
    if missing:
        rows.sort(key=lambda r: (r["name"] not in values, -values.get(r["name"], [0])[0], r["name"]))
        for rank, row in enumerate(rows, 1):
            if row["name"] in values:
                row["elo"], row["eloLo"], row["eloHi"] = values[row["name"]]
                row["rank"] = rank
    counts = dict(games=100*len(matches), pairings=len(matches), expectedPairings=len(expected),
                  historicalPairings=historical, newPairings=len(matches)-historical,
                  expectedNewPairings=len(expected)-historical, gamesPerPlayerAtCompletion=100*(len(ACTIVE)-1),
                  calibrationGames=100*len(calibrations), historicalCalibrations=0,
                  newCalibrations=len(calibrations), expectedGames=100*len(expected))
    methods = dict(
        repetitions=REPS, seed=SEED, confidence=.95, levels=LADDER,
        pool=f"The Bradley–Terry fit uses only completed games among these {len(ACTIVE)} players. Each player contributes half a virtual draw spread over played opponents, giving one virtual draw per player in a complete round robin.",
        schedule=f"The {len(RIVALS)} external engines and NNUE Benchmark contribute {historical} original pairings. Each of the {len(expected)} scheduled matches uses 50 openings in both colors and requests 20 ms per move. Clock load and concurrency vary across runs.",
        calibration="The scale follows the one-million-game JEPAfish evaluator against four limited Stockfish 19 settings. These 400 games set the Elo offset in each resample and are excluded from the round-robin records. All ratings are local estimates.",
        bootstrap=f"The {REPS:,} bootstrap samples draw whole opening pairs with replacement, sharing draws across every match and the calibration ladder. Intervals use percentile limits without multiple-comparison correction.",
        gaps=f"Pool differences use matched Elo fits. Direct matches report WDL and opening-pair intervals. The common field comparison measures percentage point differences against the same {len(RIVALS)} external opponents. Each difference is dev minus base.",
        pending=f"Elo, intervals and rank remain provisional until all {len(expected)} matches finish. Players without a path to the calibration anchor remain unrated. Missing comparisons and unbounded Elo endpoints are null.",
    )
    return dict(schema=1, final=not missing, poolComplete=not missing, provisional=bool(missing),
                counts=counts, historical=dict(source="championship.json", pairings=historical,
                                               games=100*historical, players=list(retained)),
                rows=rows, matches=matches, calibrations=calibrations,
                independentCalibration={BIG: independent}, poolGaps=gaps,
                directMatches={k: direct(trials, common, p) for k, p in comparisons.items()},
                pairedField={k: paired_external(trials, common, p) for k, p in comparisons.items()},
                missing=missing, methods=methods)


def build(extend=False):
    if extend:
        return display(active_build())
    from four_arena import PLAYERS, completed
    assert len(PLAYERS)==5 and set(PLAYERS)=={BIG,STANDARD,BLIND_JEPA,BLIND_STANDARD,LARGE}
    players=PLAYERS
    comparisons=CONTRASTS
    names=[*OLD,*players]
    trials,history,order=original()
    expected=[(a,b) for a in players for b in OLD]+list(combinations(players,2))
    required={frozenset(k) for k in expected}
    assert len(names)==len(set(names)) and SMALL not in names
    pool_size=len(names)*(len(names)-1)//2
    historical_size=len(OLD)*(len(OLD)-1)//2
    assert len(required)==pool_size-historical_size
    seen=set()
    for trial in completed():
        key=pool_key(trial)
        pair=frozenset(key)
        assert pair in required and pair not in seen, key
        check_trial(trial,order)
        seen.add(pair)
        trials[key]=trial
    missing=[dict(dev=a,base=b) for a,b in expected if frozenset((a,b)) not in seen]
    for level in LADDER:
        t=arena.checked("1m",level)
        if t is not None:
            assert key_of(t)==(BIG,level)
            check_trial(t,order)
            trials[BIG,level]=t
    assert len({v["results"]["id"] for v in trials.values()})==len(trials)
    matches,calibrations=[],[]
    for key,t in sorted(trials.items(),key=lambda kv:kv[1]["results"]["id"]):
        assert SMALL not in key
        (calibrations if key[1] in LADDER else matches).append(leg(key,t))
    assert len(matches)==historical_size+len(seen) and 8<=len(calibrations)<=12
    ladder,_=ladders(trials)
    assert ladder.pop(SMALL) is None
    for n in ANCHORS:
        assert ladder[n]==history["independentCalibration"][n]
    common,separate=draws()
    ratings={}
    gaps={k:None for k in comparisons}
    if not missing:
        assert len(matches)==pool_size
        anchored={k:v for k,v in trials.items() if k[1] not in LADDER or k[0] in ANCHORS}
        ratings=estimate(anchored,names,LADDER,ANCHORS,repetitions=REPS)
        raw=balanced(anchored,names,common,separate,ratings)
        for tag,pair in comparisons.items():
            a,b=pair
            gaps[tag]=contrast(raw[:,names.index(a)]-raw[:,names.index(b)],pair)
    rows=standings(trials,names,ratings)
    if missing:
        interim=provisional_ratings(trials,names,common,separate,gaps,comparisons)
        rows.sort(key=lambda r:(r["name"] not in interim,-interim.get(r["name"],[0])[0],r["name"]))
        for rank,row in enumerate(rows,1):
            if row["name"] in interim:
                row["elo"],row["eloLo"],row["eloHi"]=interim[row["name"]]
                row["rank"]=rank
    counts=dict(games=100*len(matches),pairings=len(matches),expectedPairings=pool_size,
                historicalPairings=historical_size,newPairings=len(seen),expectedNewPairings=len(required),
                gamesPerPlayerAtCompletion=100*(len(names)-1),calibrationGames=100*len(calibrations),
                historicalCalibrations=8,newCalibrations=len(calibrations)-8)
    additions="Five"
    result=dict(schema=1,final=not missing,poolComplete=not missing,provisional=bool(missing),counts=counts,
                historical=history,rows=rows,matches=matches,
                calibrations=calibrations,independentCalibration=ladder,poolGaps=gaps,
                directMatches={k:direct(trials,common,p) for k,p in comparisons.items()},
                pairedField={k:paired_field(trials,common,p) for k,p in comparisons.items()},
                missing=missing,
                methods=dict(repetitions=REPS,seed=SEED,confidence=.95,levels=LADDER,
                  pool=f"The Bradley–Terry fit uses completed tournament legs. Each player contributes half a virtual draw spread across played opponents. In the complete {len(names)}-player field this gives one virtual draw per player. The original Stockfish 19 ladder calibrations for Classic JEPAfish and Classic Benchmark NNUE anchor the mean of those two players.",
                  schedule=f"The original {len(OLD)}-player championship contributes {historical_size} pairings. {additions} new players face all {len(OLD)} historical players and each other. Every leg has 50 color-reversed opening pairs and 20 ms per move. Clock load and concurrency vary across runs. The historical Classic JEPAfish versus Classic Benchmark NNUE match alone uses a separate opening book.",
                  calibration="independentCalibration gives [Elo, lower95, upper95] from four 100-game limited Stockfish 19 matches. These games never enter player records. The separate 1M JEPAfish estimate appears when its ladder is complete, without affecting the scale. The other new players have no standalone ladder here. All ratings are local estimates.",
                  bootstrap="Each sample draws whole opening pairs with replacement, sharing the same draws across all players and calibrations on the common book. The historical direct match gets independent draws. Intervals use percentile limits. Individual comparisons are unadjusted for multiplicity.",
                  gaps="poolGaps estimate paired differences using the same fits and draws as the full standings. directMatches give actual WDL with OpenBench intervals and paired opening bootstrap intervals. pairedField uses percentage point differences against the same 18 historical opponents. Each comparison is dev minus base.",
                  pending=f"Elo, intervals and rank are provisional until all {pool_size} tournament legs finish. Opponent schedules are uneven while play continues. Players without a path through completed matches to both calibration anchors remain unrated. Null also denotes missing comparisons or unbounded Elo endpoints. Historical standings remain separately available."))
    result=display(result)
    assert SMALL not in json.dumps(result)
    return result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run without optimization to enable data checks")
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--final",action="store_true",help="require 253 complete tournament legs")
    parser.add_argument("--check",action="store_true",help="read and compare the saved snapshot")
    args=parser.parse_args()
    data=build()
    if args.final and not data["final"]:
        parser.error(f"{len(data['missing'])} of 100 new legs still pending")
    payload=(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf8")
    if args.check:
        if DEST.read_bytes()!=payload:
            raise ValueError("Snapshot differs from the currently completed matches")
    else:
        DEST.parent.mkdir(exist_ok=True)
        tmp=DEST.with_suffix(".json.tmp")
        tmp.write_bytes(payload)
        tmp.replace(DEST)
    print("Verified 18 original standings and intervals")
    print(data["counts"])
    print("Pool gaps",data["poolGaps"])
