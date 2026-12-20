"""Paired concept × search contrasts for the completed million-game Arena.

Run .venv/Scripts/python.exe -B bench/concept_interaction.py [--check].
Requires the audited OpenBench manifests used by four_ratings.active_build.
"""
import argparse
import json
from itertools import combinations

import numpy as np

import four_ratings as ratings


OUTPUT = ratings.ROOT / "public/study-data/concept-interaction.json"
A, B, C, D = ratings.SUPER, ratings.SUPER_BLIND, ratings.BIG, ratings.BLIND_JEPA
CELLS = dict(A=A, B=B, C=C, D=D)
PAIRS = dict(labelsLive=(A, B), labelsFull=(C, D), searchNamed=(A, C), searchLatent=(B, D))


def load(field):
    """Validate identity, full coverage and opening correspondence before pairing."""
    # A retired engine's games remain archived. Only active pairings belong
    # in the refit, including in the reference for the omission checks.
    # Published IDs use "Classic Benchmark NNUE" for the archived match key
    # "Benchmark NNUE". Validate those names against the original manifests.
    published = {ratings.display(name): name for name in ratings.ACTIVE}
    expected = {frozenset(pair) for pair in combinations(published, 2)}
    matches = field["matches"]
    assert field["final"] and {row["name"] for row in field["rows"]} == set(published)
    assert len(matches) == field["counts"]["pairings"] == len(expected)
    assert {frozenset((m["dev"], m["base"])) for m in matches} == expected
    assert len({m["id"] for m in matches}) == len(expected)
    assert all(m["games"] == 100 for m in matches) and field["counts"]["games"] == 100 * len(expected)
    scores, ids = {}, {}
    order = None
    for trial in ratings.active_trials():
        a, b = ratings.pool_key(trial)
        order = order or sorted(trial["openings"])
        ratings.check_trial(trial, order)
        trial_id = trial["results"]["id"]
        pts = ratings.points(trial)
        if (a, b) in ids:
            assert ids[a, b] == trial_id and np.array_equal(pts, scores[a, b])
            continue
        ids[a, b] = ids[b, a] = trial_id
        scores[a, b], scores[b, a] = pts, 2 - pts
    assert len(ids) == 2 * len(expected)
    assert all(ids[published[m["dev"]], published[m["base"]]] == m["id"] for m in matches)
    return scores, ids


def summary(series):
    estimate, lo, hi = ratings.triple(series)
    return dict(estimate=estimate, lo=lo, hi=hi)


def contrasts(samples):
    """Subtract unrounded estimates within each shared bootstrap fit."""
    effects = {key: samples[x] - samples[y] for key, (x, y) in PAIRS.items()}
    effects["interaction"] = effects["labelsLive"] - effects["labelsFull"]
    return {key: summary(values) for key, values in effects.items()}


def analyze(scores, draws, omit=()):
    roster = [p for p in ratings.ACTIVE if p not in omit]
    rivals = [p for p in ratings.RIVALS if p not in omit]
    # The constant calibration shift cancels in every within-draw contrast.
    games = (1 - np.eye(len(roster))) * 100
    raw = np.column_stack([sum(scores[p, q] for q in roster if p != q) for p in roster])
    points = draws @ raw
    fits = np.concatenate([ratings.centered_partial(points[i:i+200], games)
                           for i in range(0, len(points), 200)])
    elo = {p: fits[:, roster.index(p)] for p in (*CELLS.values(), ratings.CONTROL)}
    external = {p: draws @ sum(scores[p, q] for q in rivals) / len(rivals)
                for p in CELLS.values()}
    return dict(omitted=omit, engines=len(roster), externalOpponents=len(rivals),
                poolElo=contrasts(elo), flagshipVsNNUE=summary(elo[A] - elo[ratings.CONTROL]),
                externalPp=contrasts(external),
                externalScorePct={k: summary(external[p]) for k, p in CELLS.items()})


def build():
    field = json.loads((ratings.ROOT / "public/arena384/field.json").read_text(encoding="utf8"))
    names = json.loads((ratings.ROOT / "arena-names.json").read_text(encoding="utf8"))
    scores, ids = load(field)
    draws = ratings.active_draws()
    result = analyze(scores, draws)
    benchmark = field["poolGaps"]["superVsRegularBenchmark"]
    assert (benchmark["dev"], benchmark["base"]) == (A, ratings.display(ratings.CONTROL))
    assert list(result["flagshipVsNNUE"].values()) == [benchmark[k] for k in ("delta", "lo", "hi")]
    for key, (x, y) in PAIRS.items():
        ref = next(g for g in field["poolGaps"].values() if g and {g["dev"], g["base"]} == {x, y})
        triple = [ref["delta"], ref["lo"], ref["hi"]]
        if x == ref["dev"]:
            assert list(result["poolElo"][key].values()) == triple
        else:
            # Inverted-CDF order statistics need not be symmetric on reversal.
            assert result["poolElo"][key]["estimate"] == -ref["delta"]
    direct = {k: draws @ scores[pair] for k, pair in PAIRS.items()}
    direct_tests = {k: dict(id=ids[pair], scorePct=summary(direct[k])) for k, pair in PAIRS.items()}
    by_rival = {r: {k: float(scores[p, r].sum()) for k, p in CELLS.items()} for r in ratings.RIVALS}
    rubi, weiss = "RubiChess 20240817", "Weiss 2"
    return dict(
        cells={k: dict(key=p, name=names[p]) for k, p in CELLS.items()},
        matches=len(ids)//2, games=field["counts"]["games"], trainingGamesPerCell=1000000,
        methods=dict(
            pairs=dict(labelsLive="A-B", labelsFull="C-D", searchNamed="A-C", searchLatent="B-D"),
            interaction="(A-B)-(C-D), equivalently (A-C)-(B-D). Positive favors labels more with live guidance.",
            poolElo="Refit the same Bradley-Terry model as the leaderboard in each draw. Common anchor cancels.",
            externalPp="Difference in score percentage points against the same external engines listed below.",
            direct="First player's score in each separate 100-game match. Differences between direct scores are distinct from pool contrasts.",
            resamples=ratings.REPS, seed=ratings.SEED, confidence=0.95,
            bootstrap="Resample 50 openings with both colors together, sharing each draw across matches. Inverted-CDF percentiles on unrounded paired contrasts.",
            limitations="Exploratory, unadjusted for multiple comparisons. Intervals condition on the engines, training seeds and run conditions. Job counts and observed timing vary. Sensitivity omissions chosen after inspecting results.",
        ),
        full=result, direct=direct_tests,
        directDifferencesPp=dict(labelsLiveMinusFull=summary(direct["labelsLive"] - direct["labelsFull"]),
                                 searchNamedMinusLatent=summary(direct["searchNamed"] - direct["searchLatent"])),
        byExternalOpponentPct=by_rival,
        sensitivity=[analyze(scores, draws, excluded) for excluded in [(rubi,), (weiss,), (rubi, weiss)]],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for validation.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    payload = (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf8")
    if args.check:
        if OUTPUT.read_bytes() != payload:
            raise ValueError("Published interaction results differ from audited matches.")
    else:
        OUTPUT.write_bytes(payload)
    for item in [data["full"], *data["sensitivity"]]:
        print(item["omitted"], item["poolElo"], item["externalPp"]["interaction"], item["flagshipVsNNUE"])
