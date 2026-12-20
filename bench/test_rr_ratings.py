"""Check ranking, the arbitrary offset and the paired-opening resample."""

import itertools
import unittest
import numpy as np

from rr_ratings import centered, estimate, FACTOR


class RoundRobin(unittest.TestCase):
    def test_sweep_and_ties(self):
        p = np.array([[50,50],[100,0],[0,100]])
        r = centered(p,100)
        np.testing.assert_allclose(r[0],0,atol=1e-9)
        self.assertTrue(np.isfinite(r).all())
        np.testing.assert_allclose(r[1],-r[2])
        self.assertAlmostEqual(r[1,0]-r[1,1],400*np.log10(201),places=5)

    def test_unequal_players(self):
        ratings = np.arange(17)*65 - 520.
        prob = 1/(1+np.exp((ratings[None,:]-ratings[:,None])/FACTOR))
        scores = 100*(prob.sum(1)-.5)
        z = centered(scores[None,:],100)[0]
        self.assertAlmostEqual(z.mean(),0)
        self.assertTrue(np.all(np.diff(z)>0))
        self.assertLess(np.max(np.abs(z-ratings)),2.0)

    def test_pair_order_and_anchor(self):
        teams = [str(i) for i in range(17)]
        anchors = {str(x):x for x in (1900,2200,2500,2800)}
        direct = tuple(teams[:2])
        trials = {}
        for pair in [*itertools.combinations(teams,2),*itertools.product(direct,anchors)]:
            starts = [("d" if pair==direct else "f")+str(n) for n in range(50)]
            trials[pair] = dict(openings=starts,pairs=[dict(opening=s,dev_points=[1,0]) for s in starts])
        r=estimate(trials,teams,anchors,direct,100)
        self.assertTrue(all(x==[2350,2350,2350] for x in r.values()))
        trials[direct]["pairs"][0]["dev_points"] = [1,1]
        r=estimate(trials,teams,anchors,direct,100)
        self.assertGreater(r[teams[0]][2],2350)
        self.assertLess(r[teams[1]][1],2350)
        del trials[direct]
        with self.assertRaises(ValueError):
            estimate(trials,teams,anchors,direct,10)


if __name__ == "__main__":
    unittest.main()
