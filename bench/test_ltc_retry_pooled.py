"""Offline fixtures only. No engines, cloud calls, or tournament archives."""
from collections import Counter
import unittest

import numpy as np

import ltc_retry_pooled as pooled


def row(name, live_moves, live_retries, fixed_moves, fixed_retries, points):
    r = dict(opening=name, points=points, equalRoot=True)
    for side, moves, retries in (("dev", live_moves, live_retries), ("base", fixed_moves, fixed_retries)):
        r[side] = Counter()
        for color in ("white", "black"):
            count = Counter(moves=moves, retries=retries, failLow=retries, attempts=4*moves,
                            nodes=1000*moves, depth=10*moves, predictions=moves if side == "dev" else 0,
                            wallNS=10_000_000*moves, timeMs=9*moves, movesWithRetries=min(moves,retries))
            r[side+color] = count
            r[side].update(count)
    return r


class ResamplingTests(unittest.TestCase):
    def test_same_pairs_different_hardware_and_game_lengths(self):
        # Local turns have 75% fewer retries while cloud turns have 50% more.
        # A direct average of the two reductions gets even the sign wrong.
        local = [row(f"local-{i}", 4,1,4,4, [1,0]) for i in range(50)]
        cloud = [row(f"cloud-{i}", 100,150,100,100, [.5,.5]) for i in range(450)]
        result = pooled.pool(local, cloud)
        expected = round(100*(1-(50+450*150)/(50*4+450*100)),6)
        self.assertEqual(result["retryReductionPct"]["estimate"], expected)
        # Resampling across strata would give a nonzero interval width.
        self.assertEqual(result["retryReductionPct"]["interval95"], [expected, expected])
        self.assertEqual(result["retryReductionPct"]["validResamples"], 5000)
        self.assertEqual(result["scorePct95"], [50.,50.])
        self.assertEqual([result[k] for k in ("wins","draws","losses","games")], [50,900,50,1000])
        self.assertEqual(result["devStats"]["ms"], 10)
        self.assertEqual(result["baseStats"]["depth"], 10)

    def test_masked_bootstrap_is_paired_with_separate_denominators(self):
        local = [row("a", 10,3,11,12, [0,1]), row("b", 9,16,9,8, [.5,.5])]
        cloud = [row("c", 7,6,6,5, [1,0]), row("d", 13,21,13,19,[1,0])]
        rng = np.random.default_rng(701)
        ids = np.column_stack((rng.integers(0,2,(5000,2)), rng.integers(2,4,(5000,2))))
        live = np.array([3,16,6,21])[ids].sum(1) / np.array([10,9,7,13])[ids].sum(1)
        fixed = np.array([12,8,5,19])[ids].sum(1) / np.array([11,9,6,13])[ids].sum(1)
        expected = np.quantile(100*(1-live/fixed), [.025,.975]).round(6).tolist()
        result = pooled.pool(local,cloud)
        self.assertEqual(result["retryReductionPct"]["interval95"], expected)
        self.assertEqual(result["scorePct95"], [50.,50.])

    def test_duplicate_title_rejected(self):
        same = row("duplicate", 2,1,2,1, [1,0])
        with self.assertRaises(ValueError):
            pooled.pool([same], [same])


if __name__ == "__main__":
    unittest.main()
