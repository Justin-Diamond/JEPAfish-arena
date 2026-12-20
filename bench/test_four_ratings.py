"""Verify provisional fits against the complete event's estimator."""
import itertools
import unittest

from four_ratings import (
    ACTIVE, ANCHORS, BIG, CLASSICAL, EXTENDED, LADDER, LARGE, LEWM, RIVALS, SUPER,
    SUPER_BENCHMARK, SUPER_BLIND, active_draws, draws, estimate, provisional_ratings,
)


def trial(prefix="common", outcome=(1, 0)):
    starts = [f"{prefix}-{i}" for i in range(50)]
    return dict(openings=starts, pairs=[dict(opening=s, dev_points=outcome) for s in starts])


class ActiveField(unittest.TestCase):
    def test_all_active_pairings_scheduled_exactly_once(self):
        import json
        from pathlib import Path
        from four_ratings import display, LIMITED
        field = json.loads((Path(__file__).resolve().parents[1] / "public/arena384/field.json").read_bytes())
        self.assertEqual(len(ACTIVE), 27)
        self.assertFalse(set(ACTIVE).intersection((ANCHORS[0], LARGE, SUPER_BENCHMARK, "Stockfish 16")))
        self.assertTrue({"Stockfish 19", LIMITED} <= set(ACTIVE))
        matches = field["matches"]
        self.assertEqual(len(matches), 351)
        self.assertEqual(len({m["id"] for m in matches}), len(matches))
        self.assertTrue(all(m["games"] == 100 and m["verified"] and m["acplComplete"] for m in matches))
        pairs = {frozenset((m["dev"], m["base"])) for m in matches}
        self.assertEqual(pairs, set(map(frozenset, itertools.combinations(map(display, ACTIVE), 2))))


    def test_only_current_jepafish_anchors_the_active_fit(self):
        players = (BIG, SUPER, SUPER_BENCHMARK)
        tests = {(BIG, level): trial() for level in LADDER}
        tests[BIG, SUPER] = trial()
        tests[SUPER, SUPER_BENCHMARK] = trial()
        common = active_draws()
        gaps = {}
        ratings = provisional_ratings(tests, players, common, common, gaps, EXTENDED, anchors=(BIG,))
        # The four equally spaced calibration levels center at 2350.
        self.assertEqual(ratings, {player: [2350, 2350, 2350] for player in players})
        self.assertEqual(gaps["superVsSuperBenchmark"]["delta"], 0)
        del tests[BIG, next(iter(LADDER))]
        self.assertFalse(provisional_ratings(tests, players, common, common, anchors=(BIG,)))


class ProvisionalRatings(unittest.TestCase):
    def setUp(self):
        self.teams = [*ANCHORS, "third"]
        self.trials = {p: trial() for p in itertools.product(ANCHORS, LADDER)}
        self.trials[ANCHORS] = trial("alternate")
        self.trials[ANCHORS]["pairs"][0]["dev_points"] = [1, 1]
        self.common, self.separate = draws()

    def fit(self):
        return provisional_ratings(self.trials, self.teams, self.common, self.separate)

    def test_balanced_matches_final_including_intervals(self):
        for name in ANCHORS:
            self.trials["third", name] = trial()
        self.trials["third", ANCHORS[0]]["pairs"][2]["dev_points"] = [0, 0]
        self.assertEqual(self.fit(), estimate(self.trials, self.teams, LADDER, ANCHORS))

    def test_disconnected_and_unplayed_stay_unrated(self):
        anchors_only = self.fit()
        self.assertEqual(set(anchors_only), set(ANCHORS))
        self.teams.extend(["fourth", "idle"])
        self.trials["third", "fourth"] = trial(outcome=(1, 1))
        self.trials["third", next(iter(LADDER))] = trial()
        self.assertEqual(anchors_only, self.fit())
        self.trials["fourth", ANCHORS[1]] = trial()
        connected = self.fit()
        self.assertEqual(set(connected), set(self.teams[:-1]))
        self.assertGreater(connected["third"][0], connected["fourth"][0])
        del self.trials[ANCHORS]
        self.assertFalse(self.fit())


if __name__ == "__main__":
    unittest.main()
