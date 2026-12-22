"""Offline checks of the 13 to 27 player tournament extension."""
from collections import Counter
from itertools import combinations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import arena_ltc_worker as worker
import ltc_cloud_play
import ltc_full_field as full
import run


class FullFieldTests(unittest.TestCase):
    def setUp(self):
        original = worker.NAMES[:13]
        names, self.pairs = full.schedule(original)
        self.assertEqual(list(combinations(original, 2)), self.pairs[:78])
        self.assertEqual(set(map(frozenset, self.pairs)), set(map(frozenset, combinations(names, 2))))
        self.enterContext(patch.multiple(worker, NAMES=names, PAIRS=self.pairs, FULL=True))
        self.enterContext(patch.object(worker, "extension", full, create=True))
        self.enterContext(patch.dict(worker.FIELD, {r: {"exe": r + ".exe", "options": []}
                                                   for r in full.RIVALS}))

    def test_complete_disjoint_queues(self):
        work = full.queues(self.pairs)
        self.assertEqual(len(work), 10)
        self.assertEqual(Counter(tuple(job) for q in work for job in q),
                         Counter(product(range(78, 351), range(50))))
        for q in work:
            self.assertEqual(Counter(leg for leg, _ in q), {leg: 5 for leg in range(78, 351)})
        with TemporaryDirectory() as temp:
            queue = Path(temp) / "queue.json"
            queue.write_text(json.dumps([[77, 42]]))
            with self.assertRaisesRegex(ValueError, "Already played"):
                ltc_cloud_play.load_queue(queue, 50)

    def test_clocks_and_native_paths(self):
        for leg, players in enumerate(self.pairs):
            args = worker.options(leg, 8)
            self.assertEqual((args.dev_label, args.base_label), players)
            self.assertEqual((args.initial_ns, args.inc_ns, args.time_margin_ns),
                             (60_000_000_000, 600_000_000, 250_000_000))
            self.assertEqual((args.games, args.book.name, args.seed, args.hash, args.max_plies),
                             (100, "final50.txt", 701, 16, 300))
            self.assertTrue(args.no_adjudication and args.no_feed)
            for side, player in zip(("dev", "base"), players):
                if player not in full.INTERNAL:
                    continue
                _, exe, model, mode, native = full.INTERNAL[player]
                if native:
                    engine = getattr(args, "dev_native", args.engine) if side == "dev" else args.engine
                    self.assertEqual(engine.name, exe)
                    self.assertEqual(getattr(args, side + "_mode"), mode)
                    self.assertEqual(getattr(args, side + "_model"), worker.ROOT / "models" / model)
                else:
                    self.assertEqual(getattr(args, side + "_engine").name, exe)
                    opts = ["Model=../models/" + model, "Mode=" + mode] if model else []
                    self.assertEqual(getattr(args, side + "_option"), opts)
        self.assertEqual(len(run.schedule(worker.options(350, 8))), 50)

    def test_restage_cannot_change_previous_result(self):
        with TemporaryDirectory() as temp:
            target = Path(temp) / "match.json"
            full.preserve(target, b"original")
            full.preserve(target, b"original")
            with self.assertRaisesRegex(ValueError, "Refusing"):
                full.preserve(target, b"new")
            self.assertEqual(target.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
