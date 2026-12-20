"""Unranked estimates for the timed pilots. No field results are refitted.

estimates(field, profiles) returns one entry per canonical pilot. The two clocks
are fitted separately. Each distinct opponent pairing receives one virtual draw
in total, including repeat legs. Both colors stay together in every resample.
Use --check to exercise the fit and print the current estimates without writing.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
FACTOR = 400 / np.log(10)
SEED, REPS = 701, 5000
NAMED = "Incremental 384 named (48k)"
BLIND = "Incremental 384 blind (48k)"
PILOTS = (
    "Super JEPAfish", "Super Blind JEPAfish", "Blind fixed window",
    "Searchless JEPAfish", "Searchless Benchmark NNUE", "Oracle JEPAfish", "Oracle Benchmark NNUE",
    "Benchmark NNUE Large", "Four-ply Oracle", "Fixed window", "JEPAfish four-ply correction",
    "Super JEPAfish (48k)", "Grid CNN 384 named (48k)", "Grid CNN 384 blind (48k)", NAMED, BLIND,
    "Neural JEPAfish (48k)",
)
AUXILIARY = {"Random legal", "Stockfish 19 (1320)"}
ARCHIVED = {"Classic JEPAfish", "Super Benchmark NNUE", "JEPAfish Large"}
ALIASES = {
    "JEPAfish": "JEPAfish 384 (1M)", "Benchmark NNUE": "Benchmark NNUE 384 (1M)",
    "JEPAfish 384 (48k)": NAMED, "Blind JEPAfish (48k)": BLIND, "384 without concept labels": BLIND,
    "JEPAfish (supplement)": "Classic JEPAfish", "Benchmark NNUE (supplement)": "Classic Benchmark NNUE",
}


def canonical(name, test=None):
    # The Classic Benchmark played Super under its old label in field leg 632.
    if test in (632,695,823,824,825,826) and name == "Benchmark NNUE":
        return "Classic Benchmark NNUE"
    return ALIASES.get(name, name)


def read(path):
    return json.loads(path.read_bytes())


@dataclass
class Leg:
    test: int
    a: str
    b: str
    games: int
    scores: np.ndarray  # Original followed by paired bootstrap scores for a.


def leg(test, tc, row=None):
    match = read(RUNS / f"match-{test}.json")
    r, cfg = match["results"], match["config"]
    assert not r["error"] and r["id"] == test and r["tc"] == cfg["tc"] == cfg["base_tc"] == tc
    if row is not None:
        assert all(row[key] == r[key] for key in ("id", "games", "dev", "base", "tc"))
        assert [row[k] for k in ("w", "d", "l")] == [r[k] for k in ("wins", "draws", "losses")]
    pairs = sorted(match["pairs"], key=lambda p: p["opening"])
    names = [p["opening"] for p in pairs]
    assert len(set(names)) == len(pairs) and 2 * len(pairs) == r["games"]
    points = np.array([p["dev_points"] for p in pairs])
    assert points.shape == (len(pairs), 2)
    assert [(points == x).sum() for x in (1, .5, 0)] == [r[k] for k in ("wins", "draws", "losses")]
    # Reuse the standalone ladder's exact draws on final50. Independent sets
    # get distinct seeds, shared opening sets get the same paired resamples.
    seed = SEED if cfg["book"] == "final50.txt" else int(sha256(repr(names).encode()).hexdigest()[:16], 16)
    order = np.random.default_rng(seed).integers(len(names), size=(REPS, len(names)))
    scores = np.r_[points.sum(), points.sum(axis=1)[order].sum(axis=1)]
    return Leg(test, canonical(r["dev"], test), canonical(r["base"], test), r["games"], scores)


def triple(values):
    bounds = np.quantile(values[1:], [.025, .975], method="inverted_cdf")
    return [round(float(v)) for v in (values[0], *bounds)]


def calibration():
    """Reproduce 2254 [2209,2299] directly from the 400 audited 20 ms games."""
    data = read(RUNS / "dozen-arena/ratings.json")
    key = "JEPAfish 384 (48k)"
    ids = [r["id"] for r in data["calibrations"] if r["dev"] == key]
    assert ids == [499, 500, 501, 503]
    levels = np.array([1900, 2200, 2500, 2800])
    scores = np.zeros(REPS + 1)
    for test, level in zip(ids, levels):
        trial = leg(test, "MT=20")
        assert trial.a == NAMED and trial.b == f"Stockfish 19 ({level})" and trial.games == 100
        assert (RUNS / f"four-arena/judge/{test}.verified").read_bytes().startswith(f"#{test} verified 100 legal games".encode())
        scores += trial.scores
    lo, hi = np.zeros_like(scores), np.full_like(scores, 5000.)
    for _ in range(36):
        mid = (lo + hi) / 2
        expected = (100 / (1 + 10 ** ((levels - mid[:, None]) / 400))).sum(axis=1)
        lo, hi = np.where(expected < scores, mid, lo), np.where(expected < scores, hi, mid)
    ratings = (lo + hi) / 2
    assert triple(ratings) == data["independentCalibration"][key] == [2254, 2209, 2299]
    return ratings, ids


def solve(legs, anchors):
    """Anchored fractional-score Bradley–Terry MLE, batched over resamples."""
    connected = set(anchors)
    while True:
        reached = connected | {x for m in legs if {m.a, m.b} & connected for x in (m.a, m.b)}
        if reached == connected:
            break
        connected = reached
    free = sorted(connected - anchors.keys())
    if not free:
        return {}
    edges = [m for m in legs if m.a in connected and {m.a, m.b} - anchors.keys()]
    design = np.zeros((len(edges), len(free)))
    targets = np.stack([e.scores for e in edges], axis=1)
    offsets = np.zeros_like(targets, dtype=float)
    totals = Counter()
    for e in edges:
        totals[frozenset((e.a, e.b))] += e.games
    games = np.array([e.games for e in edges], dtype=float)
    prior = games / [totals[frozenset((e.a, e.b))] for e in edges]
    for i, e in enumerate(edges):
        for name, sign in ((e.a, 1), (e.b, -1)):
            if name in anchors:
                offsets[:, i] += sign * (anchors[name] - 2000.) / FACTOR
            else:
                design[i, free.index(name)] = sign
    estimates = np.zeros((len(targets), len(free)))
    for start in range(0, len(targets), 256):
        rows = slice(start, start + 256)
        x = estimates[rows]
        for _ in range(60):
            p = 1 / (1 + np.exp(-(x @ design.T + offsets[rows])))
            residual = ((targets[rows] + prior / 2) - (games + prior) * p) @ design
            if np.max(np.abs(residual)) < 1e-7:
                break
            weights = (games + prior) * p * (1 - p)
            h = design.T @ (weights[:, :, None] * design)
            step = np.linalg.solve(h, residual[:, :, None])[:, :, 0]
            x += step / np.maximum(1, np.abs(step).max(axis=1, keepdims=True) / 2)
        else:
            raise ArithmeticError("Pilot Elo fit did not converge")
    return {name: 2000 + FACTOR * estimates[:, i] for i, name in enumerate(free)}


def report(name, tc, matches, fitted):
    legs = [m for m in matches if name in (m.a, m.b)]
    games = sum(m.games for m in legs)
    small = tc == "MT=26"
    row = dict(elo=None, lo=None, hi=None, games=games, tc=tc, testIds=sorted(m.test for m in legs),
               regularized=False, sparse=False, extrapolated=small, method="Unrated",
               note="No timed games connected to a rated opponent.")
    if name not in fitted:
        return row
    elo, lo, hi = triple(fitted[name])
    scores = sum(m.scores if name == m.a else m.games - m.scores for m in legs)
    # A virtual draw makes every optimizer result finite. Do not mistake
    # a tail made entirely of virtual draws for measured precision.
    no_lower = np.mean(scores[1:] == 0) >= .025
    no_upper = np.mean(scores[1:] == games) >= .025
    sparse = no_lower or no_upper
    notes = [
        "Unofficial 26 ms extrapolation from the 20 ms JEPAfish 48k calibration (2254). The effect of changing clocks is unknown."
        if small else "Unofficial 20 ms estimate with Arena ratings held fixed.",
        "One virtual draw per distinct matchup.",
    ]
    if scores[0] in (0, games):
        lo = hi = None
        notes.append("A sweep leaves the rating prior-dependent. Paired resampling cannot measure its uncertainty.")
    else:
        notes.append("95% interval from 5,000 opening-pair resamples" +
                     (" including the 20 ms calibration." if small else "."))
        if sparse:
            # Re-drawing only losses (or only wins) cannot bound that tail.
            if no_lower:
                lo = None
            if no_upper:
                hi = None
            notes.append("Near-sweep. An endpoint is withheld where at least 2.5% of resamples are sweeps.")
    if any({m.a, m.b} & AUXILIARY for m in legs):
        notes.append("Random and limited engines have fitted strengths, without assumed ratings.")
    return dict(row, elo=elo, lo=lo, hi=hi, method="Anchored Bradley–Terry", regularized=True,
                sparse=bool(sparse), note=" ".join(notes))


def estimates(field, profiles):
    """Return unranked timed estimates without mutating either input."""
    players = {canonical(r["name"]): r["elo"] for r in field["rows"]}
    fixed = {k: v for k, v in players.items() if v is not None and k not in ARCHIVED}
    occupied = {m["id"] for key in ("matches", "calibrations") for m in field.get(key, [])}
    pilots = [p for p in PILOTS if p not in players]
    timed = {"MT=20": [], "MT=26": []}
    seen = set()
    for row in sorted(profiles["matches"], key=lambda m: m["id"]):
        test, tc = row["id"], row["tc"]
        if test in occupied or test == 502 or tc not in timed:
            continue
        a, b = (canonical(row[k], test) for k in ("dev", "base"))
        if {a, b} & ARCHIVED:
            continue
        if not ({a, b} & set(pilots)):
            continue
        assert test not in seen and a != b
        assert all((name.endswith("(48k)")) == (tc == "MT=26") for name in (a, b))
        seen.add(test)
        timed[tc].append(leg(test, tc, row))
    assert 502 not in occupied
    assert (RUNS / "dozen-arena/502.verified").read_bytes().startswith(b"#502 verified 200 legal games")
    bridge = leg(502, "MT=26")
    assert (bridge.a, bridge.b, bridge.games) == (NAMED, BLIND, 200)
    timed["MT=26"].append(bridge)
    small, ids = calibration()
    fitted = {"MT=20": solve(timed["MT=20"], fixed), "MT=26": solve(timed["MT=26"], {NAMED: small})}
    out = {}
    for name in pilots:
        if name == NAMED:
            elo, lo, hi = triple(small)
            out[name] = dict(elo=elo, lo=lo, hi=hi, games=400, tc="MT=20", testIds=ids,
                             regularized=False, sparse=False, extrapolated=False, method="Stockfish calibration",
                             note="Independent 20 ms estimate against four limited Stockfish 19 settings. "
                                  "95% interval from 5,000 opening-pair resamples. No official rank.")
        else:
            tc = "MT=26" if name.endswith("(48k)") else "MT=20"
            out[name] = report(name, tc, timed[tc], fitted[tc])
    return out


def check():
    score = np.array([75., 75.])
    trial = Leg(1, "pilot", "fixed", 100, score)
    isolated = Leg(2, "solo", "stranded", 100, score)
    estimate = solve([trial, isolated], {"fixed": 2000})
    assert set(estimate) == {"pilot"}
    assert np.allclose(estimate["pilot"], 2000 + 400 * np.log10(75.5 / 25.5))
    split = Leg(3, "fixed", "pilot", 50, (100 - score) / 2)
    assert np.allclose(solve([split, split], {"fixed": 2000})["pilot"], estimate["pilot"])
    winless = Leg(4, "zero", "fixed", 100, np.zeros(4))
    sweep = report("zero", "MT=20", [winless], solve([winless], {"fixed": 2000}))
    assert sweep["sparse"] and sweep["elo"] < 2000 and sweep["lo"] is sweep["hi"] is None
    near = Leg(5, "rare", "fixed", 100, np.array([.5, 0., .5, 1.]))
    edge = report("rare", "MT=20", [near], solve([near], {"fixed": 2000}))
    assert edge["sparse"] and edge["lo"] is None and edge["hi"] > edge["elo"]
    assert canonical("JEPAfish") != canonical("Classic JEPAfish")
    assert canonical("Benchmark NNUE", 632) != canonical("Benchmark NNUE")
    assert canonical("Blind JEPAfish (48k)") == BLIND


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check()
    field = read(RUNS / "four-arena/field.json")
    profiles = read(ROOT / "public/arena384/profiles.json")
    data = estimates(field, profiles)
    if args.check:
        included = {i for row in data.values() for i in row["testIds"]}
        assert included.isdisjoint(m["id"] for m in field["matches"])
        assert included.isdisjoint(m["id"] for m in profiles["matches"] if m["tc"].startswith("N="))
        assert len(json.dumps(data, allow_nan=False)) > 0
    for name, row in data.items():
        print(name, row["elo"], [row["lo"], row["hi"]], row["tc"], row["games"], row["testIds"])
