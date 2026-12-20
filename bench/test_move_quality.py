"""Sanity checks for the paired move-choice contrasts."""
import unittest
from move_quality import summary


class MatchedMoves(unittest.TestCase):
    def test_identical_choices_have_zero_weighted_gain(self):
        rows = [dict(source="H1",moves=["a", "a", "a"])]
        out = summary(rows,0,2)
        self.assertEqual((out["changed"],out["mean_cp"],out["interval_cp"]),(0,0,[0,0]))

    def test_denominator_direction_and_clustering(self):
        def decision(delta):
            return dict(source="H1", moves=["a","a","b"], judge={"a":{"cp":0},"b":{"cp":delta}},
                        deep={"a":{"cp":0},"b":{"cp":-delta}})
        rows = [decision(t) for t in (17, -10, 9)] + [dict(source="H1",moves=["c"]*3)]
        out = summary(rows,1,2)
        self.assertEqual((out["better"],out["worse"],out["close"]),(1,1,1))
        self.assertEqual(out["mean_cp"],4)
        self.assertEqual(out["interval_cp"],[4,4])
        self.assertEqual(summary(rows,1,2,True)["mean_cp"],-4)
        self.assertEqual(summary(rows,2,1)["mean_cp"],-4)


if __name__=="__main__":
    unittest.main()
