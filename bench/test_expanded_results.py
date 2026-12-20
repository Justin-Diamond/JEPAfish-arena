"""Check the two-engine scorecard without running chess engines or reading replays."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import expanded_results as report


def trial(number, dev, name, pair):
    pairs = [{"opening": str(i), "dev_points": pair} for i in range(50)]
    return {
        "config": {"book": report.BOOK},
        "pairs": pairs,
        "results": {
            "id": number,
            "dev": dev,
            "base": name,
            "games": 100,
            "wins": pair.count(1) * 50,
            "draws": pair.count(0.5) * 50,
            "losses": pair.count(0) * 50,
        },
    }


class ExpandedTests(unittest.TestCase):
    def test_two_ladders_and_field_only_totals(self):
        trials = {}
        fish, control = report.DIRECT
        swept = next(iter(report.FIELD))
        for i, (dev, name) in enumerate(sorted(report.EXPECTED), 1):
            pair = [1, 0]
            if name == control or (dev == fish and name == swept):
                pair = [1, 1]
            elif dev == control and name in report.LADDER:
                pair = [0.5, 0]
            trials[dev, name] = trial(i, dev, name, pair)

        def judge(t, *_):
            res = t["results"]
            loss = 10 if res["dev"] == fish else 20
            if res["base"] not in report.FIELD:
                loss = 999
            rows = [
                {
                    "opening": p["opening"],
                    "eligible": {"dev": 2},
                    "samples": [
                        {"side": "dev", "stage": phase, "loss_cp": loss, "match": False}
                        for phase in ("early", "late")
                    ],
                }
                for p in t["pairs"]
                for _ in range(2)
            ]
            return {
                "dev": {"n": 200, "acpl": loss},
                "base": {"n": 200, "acpl": 25},
                "records": rows,
            }, True

        with (
            tempfile.TemporaryDirectory() as scratch,
            patch.object(report, "JUDGE", Path(scratch)),
            patch.object(report, "validate", return_value={}),
            patch.object(report, "measurements", return_value=({}, {})),
            patch.object(
                report,
                "footprint",
                side_effect=lambda name, _: (399817 if name == fish else 201481, 1, 2, "", ""),
            ),
            patch.object(report, "judge", side_effect=judge),
            patch.object(
                report,
                "verified_readings",
                return_value={
                    "dev": {"moves": 100, "h6": 100, "wallNS": 100},
                    "base": {"moves": 100, "wallNS": 100},
                },
            ),
        ):
            data, _ = report.build(trials, final=True)
        players = len(report.FIELD)
        total = 100 * players
        diff = round(50 / players, 2)
        self.assertEqual(
            {k: len(data[k]) for k in ("rows", "matches", "benchmarkMatches", "calibrations")},
            {"rows": players+2, "matches": players+1, "benchmarkMatches": players, "calibrations": 8},
        )
        self.assertEqual(
            data["counts"],
            {"games": 2*total+100, "fieldGames": 2*total, "directGames": 100, "calibrationGames": 800},
        )
        a, b, rival = data["rows"][:3]
        self.assertEqual([a["games"], b["games"], a["w"], b["w"]], [total, total, total//2+50, total//2])
        self.assertEqual([a["n"], b["n"], a["acpl"], b["acpl"]], [2*total, 2*total, 10, 20])
        self.assertEqual(a["elo"], 2350)
        self.assertLess(b["elo"], a["elo"])
        self.assertEqual(data["horizons"]["6"], total)
        self.assertEqual(
            (rival["name"], rival["l"], rival["elo"], rival["sweepBound"]), (swept, 100, None, -483)
        )
        self.assertEqual(data["matches"][0]["sweepBound"], 483)
        self.assertIsNone(data["matches"][0]["delta"])
        direct = data["matches"][-1]
        self.assertEqual(
            [direct[k] for k in ("dev", "name", "group", "w", "l", "acpl", "oppAcpl")],
            [fish, control, "Benchmark", 100, 0, 999, 25],
        )
        self.assertTrue(
            all(m["dev"] == control and m["name"] in report.FIELD for m in data["benchmarkMatches"])
        )
        self.assertEqual(
            [
                data["pairedField"][k]
                for k in ("fishScorePct", "benchmarkScorePct", "deltaPp", "loPp", "hiPp")
            ],
            [round(50 + 50/players, 2), 50, diff, diff, diff],
        )

    def test_cluster_by_opening_despite_different_orders(self):
        fish, control = report.DIRECT
        trials = {}
        for i, name in enumerate(report.FIELD):
            a = trial(2 * i, fish, name, [1, 1])
            b = trial(2 * i + 1, control, name, [1, 1])
            for t in (a, b):
                for pair in t["pairs"][:25]:
                    pair["dev_points"] = [0, 0]
            b["pairs"].reverse()
            trials[fish, name], trials[control, name] = a, b
        self.assertEqual(report.paired_field(trials)["loPp"], 0)
        self.assertEqual(report.paired_field(trials)["hiPp"], 0)
        self.assertIsNone(report.paired_field({}))

    def test_incomplete_release_cannot_replace_existing_results(self):
        with self.assertRaisesRegex(ValueError, "Missing matches"):
            report.build({}, final=True)
        with self.assertRaisesRegex(ValueError, "separate"):
            report.create(report.ROOT)


if __name__ == "__main__":
    unittest.main()
