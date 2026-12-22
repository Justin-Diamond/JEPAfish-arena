"""Exercise the game clock without posting games to OpenBench."""
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import chess
import chess.pgn
import run


class ClockTests(unittest.TestCase):
    def test_color_reversal_increment_and_flag(self):
        clocks = []
        def reply(board, limit, **kwargs):
            clocks.append((limit.white_clock, limit.black_clock, limit.white_inc, limit.black_inc))
            return SimpleNamespace(move=next(iter(board.legal_moves)), info={"depth": 4})
        engine = SimpleNamespace(play=reply, close=lambda: None)
        opts = run.options(["--clock", "60+0.6", "--dev-engine", "a", "--base-engine", "b",
                            "--no-feed", "--no-adjudication"])
        # White spends two seconds, Black one, then White flags on the exact deadline.
        ns = [0, 2_000_000_000, 0, 1_000_000_000, 0, 58_600_000_000] * 2
        with TemporaryDirectory() as tmp, patch.object(run, "RUNS", Path(tmp)), \
             patch.object(run.time, "perf_counter_ns", side_effect=ns):
            (Path(tmp) / "replays").mkdir()
            scores, pgns, stats = run.pair(opts, dict(dev=engine, base=engine), 42, 0, ("Test", chess.Board()))
            self.assertEqual(scores, (0, 2))
            self.assertEqual(clocks, [(60, 60, .6, .6), (58.6, 60, .6, .6), (58.6, 59.6, .6, .6)] * 2)
            for side in ("dev", "base"):
                self.assertEqual(stats[side + "_flags"], 1)
                self.assertEqual(stats[side + "_moves"], 2)
                self.assertEqual(stats[side + "_wall_ns"], 3_000_000_000)
            for i, pgn in enumerate(pgns, 1):
                game = chess.pgn.read_game(io.StringIO(pgn))
                self.assertFalse(game.errors)
                self.assertEqual(game.headers["Termination"], "time forfeit")
                self.assertEqual(game.headers["TimeControl"], "60+0.6")
                self.assertEqual(len(list(game.mainline_moves())), 2)
                replay = json.loads((Path(tmp) / "replays" / f"42-{i}.json").read_text())
                self.assertEqual(replay["frames"][-1]["flag"]["overNs"], 0)

    def test_controls(self):
        self.assertEqual(run.options([]).tc, "N=8000")
        self.assertEqual(run.search_limit(run.options(["--movetime", "20"])).time, .02)
        self.assertEqual(run.flag_result(chess.Board("8/8/8/8/8/6k1/8/KQ6 w - - 0 1")), "1/2-1/2")
        self.assertEqual(run.flag_result(chess.Board("8/8/8/8/8/6k1/8/KQ6 b - - 0 1")), "1-0")


if __name__ == "__main__":
    unittest.main()
