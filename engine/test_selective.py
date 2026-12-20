"""Regression checks for the separate -Selective research executable."""
import json
import unittest

from test_engine import CASES, HERE, PREDICTOR, chess, embed, flex_horizon, forecast, score, unpack
from test_first import HORIZONS, SHAPES, uci

ENGINE = HERE / "jepa-select.exe"
MODEL = HERE.parent / "models" / "JEPAfish-v1.nnue"


@unittest.skipUnless(ENGINE.exists() and MODEL.exists(), "requires -Selective and JEPAfish-v1")
class Selective(unittest.TestCase):
    def run_search(self, mode, boards, limit):
        commands = [f"setoption name Model value {MODEL}", f"setoption name Mode value {mode}"]
        for board in boards:
            commands += ["position fen " + board.fen(), limit, "ucinewgame"]
        output = uci(commands, ENGINE)
        self.assertNotIn("ERROR", output)
        blocks = output.split("bestmove ")
        self.assertEqual(len(blocks), len(boards) + 1)
        for board, block, next_block in zip(boards, blocks, blocks[1:]):
            move = board.parse_uci(next_block.splitlines()[0])
            row = json.loads(block.split("info string jepa ")[1])
            last = block.split("info depth ")[-1].splitlines()[0]
            pv = last.split(" pv ")[1].split()
            self.assertEqual(move.uci(), pv[0])
            replay = board.copy()
            for step in pv:
                replay.push_uci(step)
            self.assertEqual(row["mode"], mode)
            yield board, move, row, last

    def test_allocation_priority(self):
        weights = unpack(MODEL, SHAPES)
        heads = unpack(str(MODEL) + ".pred", PREDICTOR * 3)
        for mode in ("allocate", "currentorder"):
            future = mode == "allocate"
            boards = [chess.Board(fen) for fen in CASES]
            for board, move, row, _ in self.run_search(mode, boards, "go nodes 4000"):
                horizon = flex_horizon(board, HORIZONS)
                i = HORIZONS.index(horizon) * 4
                child = board.copy()
                child.push(move)
                z = embed(child, weights, child.turn)
                value = forecast(z, heads[i:i+4]) if future else z
                self.assertAlmostEqual(row["priorityCp"], -100 * score(value, weights)[0], delta=.502)
                self.assertEqual(row["prioritySource"], "forecast" if future else "current")
                self.assertEqual(row["predictions"], board.legal_moves.count() if future else 0)
                self.assertNotIn("forecastBiasCp", row)

    def test_ordering_keeps_quiet_leaf_scores(self):
        # No check, capture or promotion is available after a first move.
        # At depth one, ordering cannot change the best static score.
        scores = []
        for mode in ("tuned", "allocate", "currentorder"):
            _, _, _, line = next(self.run_search(mode, [chess.Board()], "go depth 1"))
            scores.append(int(line.split("score cp ")[1].split()[0]))
        self.assertEqual(len(set(scores)), 1)

    def test_checks_and_promotions(self):
        mate = chess.Board()
        for san in ("f3", "e5", "g4"):
            mate.push_san(san)
        promote = chess.Board("7k/P7/8/8/8/8/8/6K1 w - - 0 1")
        for mode in ("tuned", "allocate", "currentorder", "foresight"):
            results = list(self.run_search(mode, [mate, promote], "go depth 3"))
            self.assertEqual(results[0][1].uci(), "d8h4")
            self.assertIn("score mate 1", results[0][3])
            self.assertEqual(results[1][1].promotion, chess.QUEEN)


if __name__ == "__main__":
    unittest.main()
