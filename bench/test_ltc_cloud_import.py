"""Exercise the cloud file format and local submission offline with fake engines."""
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import ltc_cloud_import as importer
import ltc_cloud_play as worker
import run


def reply(board, *_args, **_kwargs):
    return SimpleNamespace(move=next(iter(board.legal_moves)), info={"depth": 1, "nodes": 42})


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        self.out = Path(self.tmp)
        self.folder = self.out / "incoming"
        self.folder.mkdir()
        self.leg = 25  # Two external players.
        self.opts = importer.options(self.leg, 4)
        self.openings = run.schedule(self.opts)
        self.hashes = {"book": "book", "dev": "dev", "base": "base"}
        self.engine = SimpleNamespace(play=reply, close=lambda: None)
        self.enterContext(patch.object(run, "RUNS", self.out))
        self.enterContext(patch.object(importer, "OUT", self.out))
        self.enterContext(patch.object(importer.arena, "OUT", self.out))
        self.enterContext(patch.object(importer, "verify_core"))
        self.service = self.enterContext(patch.object(importer.arena, "service"))
        self.verify = self.enterContext(patch.object(importer.arena, "verify"))
        self.enterContext(patch.object(importer.arena, "refresh"))
        self.enterContext(patch.object(importer, "existing_test", return_value=None))
        self.start = self.enterContext(patch.object(run, "start_players", return_value=({}, self.hashes)))
        self.new_test = self.enterContext(patch.object(importer, "LocalTest"))
        self.server = self.new_test.return_value
        self.server.id = 222
        self.server.close.return_value = {"id": 222, "games": 100, "error": False}

    def write_pair(self, index):
        path = self.folder / f"{self.leg}-{index}.json"
        # The first reply takes 500 ms. The next reply arrives exactly as the player flags.
        self.assertEqual(self.opts.time_margin_ns, 250_000_000)
        ticks = [0, 500_000_000, 0, self.opts.initial_ns + self.opts.time_margin_ns] * 2
        with redirect_stdout(io.StringIO()), patch.object(run.time, "perf_counter_ns", side_effect=ticks):
            worker.play_pair(self.opts, {"dev": self.engine, "base": self.engine}, self.hashes,
                             self.leg, index, self.openings[index], path)
        return path

    def test_complete_only_then_recheck_without_duplicate(self):
        for index in range(49):
            self.write_pair(index)
        importer.import_ready(self.folder)
        self.start.assert_not_called()
        last = self.write_pair(49)
        record = json.loads(last.read_bytes())
        last.write_text("{}", encoding="utf8")
        with self.assertLogs(level="ERROR"), self.assertRaises(RuntimeError):
            importer.import_ready(self.folder)
        self.service.assert_not_called()
        self.new_test.assert_not_called()
        run.snapshot(last, record)
        importer.import_ready(self.folder, check_only=True)
        self.service.assert_not_called()
        importer.import_ready(self.folder)
        self.assertEqual(self.server.submit.call_count, 50)
        self.server.close.assert_called_once_with(False)
        manifest = json.loads((self.out / "match-222.json").read_bytes())
        self.assertEqual(len(manifest["pairs"]), 50)
        self.assertEqual(manifest["config"]["jobs"], 4)
        scores = json.loads((self.folder / f"{self.leg}-0.json").read_bytes())["scores"]
        self.assertEqual(manifest["pairs"][0]["dev_points"], [score / 2 for score in scores])
        for number in range(1, 101):
            game = json.loads((self.out / "replays" / f"222-{number}.json").read_bytes())
            self.assertEqual(game["testId"], 222)
            self.assertEqual(game["frames"][-1]["flag"]["overNs"], self.opts.time_margin_ns)
            self.assertTrue(game["pgn"].startswith('[Event "OpenBench 222"]\n'))
            args = self.server.submit.call_args_list[(number - 1) // 2].args
            self.assertEqual(game["pgn"], args[2][(number - 1) % 2])
        importer.import_ready(self.folder)
        self.assertEqual(self.verify.call_count, 2)
        self.new_test.assert_called_once()

    def test_invalid_pair_data(self):
        path = self.write_pair(0)
        valid = json.loads(path.read_bytes())
        for key, mutate in {
            "hash": lambda p: p["sha256"].update(book="wrong"),
            "option": lambda p: p["config"].update(hash=128),
            "score": lambda p: p["scores"].reverse(),
            "stat": lambda p: p["stats"].update(dev_nodes=-1),
            "clock": lambda p: p["games"][0]["frames"][-1]["flag"].update(overNs=5),
            "color": lambda p: p["games"].reverse(),
            "leg": lambda p: p.update(leg=0),
            "round": lambda p: p["games"][0].update(gameNumber=1.0),
            "moves": lambda p: p["games"][0].update(pgn=p["games"][0]["pgn"] + " bogus"),
        }.items():
            with self.subTest(key=key):
                broken = json.loads(path.read_bytes())
                mutate(broken)
                with self.assertRaises(ValueError):
                    importer.check_pair(broken, self.leg, 0, self.openings[0], valid["config"], self.hashes)

    def test_orphaned_test_and_started_local_match(self):
        manifest = {"config": {"dev_label": self.opts.dev_label, "base_label": self.opts.base_label,
                               "tc": self.opts.tc, "games": 100}}
        importer.existing_test.return_value = (221,)
        with self.assertRaises(ValueError):
            importer.submit(self.opts, {}, [])
        importer.existing_test.return_value = None
        run.snapshot(self.out / "match-221.json", manifest)
        for index in range(50):
            (self.folder / f"{self.leg}-{index}.json").touch()
        importer.import_ready(self.folder)
        self.start.assert_not_called()
        self.new_test.assert_not_called()

    def test_failed_submission_requires_review(self):
        data = json.loads(self.write_pair(0).read_bytes())
        manifest = {"config": data["config"], "cloud": {"leg": self.leg}, "pairs": []}
        self.server.submit.side_effect = TimeoutError("Unknown outcome")
        self.server.close.return_value = {"id": 222, "games": 2, "error": True}
        with self.assertRaises(TimeoutError):
            importer.submit(self.opts, manifest, [data])
        self.server.close.assert_called_once_with(True)
        with self.assertLogs(level="ERROR"), self.assertRaises(RuntimeError):
            importer.import_ready(self.folder)
        self.new_test.assert_called_once()
        self.server.submit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
