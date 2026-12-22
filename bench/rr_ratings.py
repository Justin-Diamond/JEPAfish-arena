"""Fractional-score Bradley–Terry ratings with opening-pair uncertainty."""

import numpy as np

FACTOR = 400 / np.log(10)


def centered(points, games_per_pair):
    """Solve the equal-schedule round robin in chunks, retaining ties as half points."""
    points = np.asarray(points, dtype=float)
    players = points.shape[1]
    games = games_per_pair * (players - 1)
    assert np.allclose(points.sum(axis=1), games * players / 2)
    # Equivalent to adding one draw per player, spread evenly over all rivals.
    targets = (points + .5) * games / (games + 1)
    initial = np.log((points + .5) / (games - points + .5))
    ratings = initial - initial.mean(axis=1, keepdims=True)
    idx = np.arange(players)
    for _ in range(28):
        probability = 1 / (1 + np.exp(ratings[:, None, :] - ratings[:, :, None]))
        error = targets - games_per_pair * (probability.sum(axis=2) - .5)
        if np.max(np.abs(error)) < 1e-7:
            return ratings * FACTOR
        w = games_per_pair * probability * (1-probability)
        jacobian = 1.0 / players - w
        jacobian[:, idx, idx] += w.sum(axis=2)
        step = np.linalg.solve(jacobian, error[..., None])[..., 0]
        ratings += step.clip(-2, 2)
        ratings -= ratings.mean(axis=1, keepdims=True)
    raise ArithmeticError("Round-robin rating fit did not converge")


def estimate(trials, names, levels, direct, repetitions=5000, *, paired_gap=None):
    """Share the opening resample across every game on the main book and its calibrations."""
    from strength import fit
    expected = len(names)*(len(names)-1)//2
    pool = {pair: t for pair, t in trials.items() if pair[1] not in levels}
    if len(pool) != expected or len({frozenset(p) for p in pool}) != expected:
        raise ValueError("A balanced complete round robin is required")
    order = sorted(next(t for p,t in pool.items() if p != direct)["openings"])
    assert len(set(order)) == 50 and set(order).isdisjoint(pool[direct]["openings"])
    main, separate = np.zeros((2, 50, len(names)))
    anchors = np.zeros((50, len(direct)))
    def points(t, shared=True):
        pairs = sorted(t["pairs"], key=lambda p: p["opening"])
        if shared:
            assert [p["opening"] for p in pairs] == order
        return np.array([sum(p["dev_points"]) for p in pairs])
    for key, t in pool.items():
        target = separate if key == direct else main
        x = points(t, key != direct)
        target[:, names.index(key[0])] += x
        target[:, names.index(key[1])] += 2 - x
    for i, player in enumerate(direct):
        for level in levels:
            anchors[:, i] += points(trials[player, level])
    gen = np.random.default_rng(701)
    def samples():
        weights = gen.multinomial(50, np.full(50, .02), repetitions)
        return np.concatenate((np.ones((1,50)), weights))
    common = samples()
    p = common @ main + samples() @ separate
    raw = np.concatenate([centered(p[i:i+200], 100) for i in range(0, len(p), 200)])
    if paired_gap is not None:
        # Use the same joint draws. The offset cancels in a within-pool difference.
        delta = raw[:, names.index(direct[0])] - raw[:, names.index(direct[1])]
        lo, hi = np.quantile(delta[1:], [.025,.975], method="inverted_cdf")
        paired_gap.update(dev=direct[0], base=direct[1], delta=round(float(delta[0]),2),
                          lo=round(float(lo),2), hi=round(float(hi),2), resamples=repetitions)
    calibration = common @ anchors
    levels = np.array(list(levels.values()))
    independent = np.stack([fit(levels, col, np.full((len(col), len(levels)), 100))
                            for col in calibration.T], axis=1)
    offset = independent.mean(axis=1) - raw[:, [names.index(n) for n in direct]].mean(axis=1)
    absolute = raw + offset[:, None]
    bounds = np.quantile(absolute[1:], [.025, .975], axis=0, method="inverted_cdf")
    return {name: [round(absolute[0, i].item()), round(bounds[0, i].item()),
                   round(bounds[1, i].item())] for i, name in enumerate(names)}
