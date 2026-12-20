"""Verify ordering-only policy inference. Build with engine/build.ps1 -Policy."""
import json
from pathlib import Path
import tempfile
import unittest

from test_engine import CASES, HERE, chess, embed, np, unpack
from test_first import SHAPES, uci

ENGINE = HERE / "jepa-policy.exe"
MODEL = HERE.parent / "models" / "JEPA-policy.nnue"
HEAD = [(32, 512), (32,), (128, 32), (128,)]
MODES = ("policy", "directpolicy")


def run(model, mode, boards, limit, engine=ENGINE):
    commands = [f"setoption name Model value {model}", f"setoption name Mode value {mode}"]
    for b in boards:
        commands.extend(["position fen " + b.fen(), limit, "ucinewgame"])
    output = uci(commands, engine)
    assert "ERROR" not in output, output
    blocks = output.split("bestmove ")
    assert len(blocks) == len(boards) + 1
    for b, block, next_block in zip(boards, blocks, blocks[1:]):
        move = b.parse_uci(next_block.splitlines()[0])
        row = json.loads(block.split("info string jepa ")[1])
        lines = [line.split(" nps ")[0] for line in block.splitlines() if line.startswith("info depth ")]
        yield b, move, row, lines


class TestPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.probe = Path(tmp.name) / "probe.nnue"
        weights = [np.zeros(shape, "<f4") for shape in SHAPES]
        heads = [np.zeros(shape, "<f4") for shape in HEAD * 2]
        # Give each policy a different favourite among otherwise tied knights.
        heads[3][chess.B1], heads[3][64 + chess.C3] = 5, 4
        heads[7][chess.G1], heads[7][64 + chess.F3] = 2, 3
        np.concatenate([a.ravel() for a in weights]).tofile(cls.probe)
        np.concatenate([a.ravel() for a in heads]).tofile(str(cls.probe) + ".policy")

    def test_ordering_and_orientation(self):
        boards = [chess.Board(), chess.Board()]
        boards[1].turn = chess.BLACK
        for mode, choices, logits in [("policy", ["b1c3", "b8c6"], [5, 4]),
                                      ("directpolicy", ["g1f3", "g8f6"], [2, 3])]:
            for expected, (_, move, row, lines) in zip(choices, run(self.probe, mode, boards, "go depth 1")):
                self.assertEqual(move.uci(), expected)
                self.assertIn("score cp 15 ", lines[-1])
                self.assertEqual([row["policyFrom"], row["policyTo"]], logits)
                self.assertEqual(row["policyCalls"], 1)
                self.assertEqual(row["policyMoves"], 20)
                self.assertEqual(row["predictions"], 0)
                self.assertNotIn("forecastBiasCp", row)

    def test_depth_gate_and_evasions(self):
        check = chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")
        for mode in MODES:
            root, evasion = run(self.probe, mode, [chess.Board(), check], "go depth 3")
            self.assertEqual(root[2]["policyCalls"], 1)
            self.assertEqual(evasion[2]["policyCalls"], 0)
            self.assertNotIn("policyFrom", evasion[2])
            deep = next(run(self.probe, mode, [chess.Board()], "go depth 4"))[2]
            self.assertGreater(deep["policyCalls"], 1)
            self.assertGreater(deep["policyMoves"], 20)

    @unittest.skipUnless(MODEL.exists(), "no trained weights yet")
    def test_trained(self):
        self.assertEqual(MODEL.read_bytes(), MODEL.with_name("JEPAfish-v1.nnue").read_bytes())
        weights = unpack(MODEL, SHAPES)
        policies = unpack(str(MODEL) + ".policy", HEAD * 2)
        for i, mode in enumerate(MODES):
            w, b, output, bias = policies[i*4:i*4+4]
            boards = [chess.Board(fen) for fen in CASES]
            for board, move, row, _ in run(MODEL, mode, boards, "go nodes 4000"):
                self.assertEqual(row["mode"], mode)
                self.assertNotIn("forecast", row)
                self.assertNotIn("forecastBiasCp", row)
                self.assertEqual(row["predictions"], 0)
                if board.is_check():
                    continue
                z = embed(board, weights, board.turn)
                logits = output @ np.maximum(0, w @ z + b) + bias
                flip = 0 if board.turn else 56
                self.assertAlmostEqual(row["policyFrom"], logits[move.from_square ^ flip], delta=.0002)
                self.assertAlmostEqual(row["policyTo"], logits[64 + (move.to_square ^ flip)], delta=.0002)

    def test_reject_missing_or_invalid(self):
        model = self.probe.with_name("bad.nnue")
        model.write_bytes(self.probe.read_bytes())
        for mode in MODES:
            result = uci([f"setoption name Model value {self.probe}", f"setoption name Model value {model}",
                          f"setoption name Mode value {mode}", "position startpos", "go depth 1", "ucinewgame"], ENGINE)
            self.assertIn("ERROR Policy not loaded", result)
            self.assertIn("bestmove 0000", result)
        for size in [0, 165119, 165121]:
            Path(str(model) + ".policy").write_bytes(bytes(size))
            self.assertIn("ERROR Invalid policy weights", uci([f"setoption name Model value {model}"], ENGINE))

    @unittest.skipUnless((HERE / "jepa-select.exe").exists(), "no selective reference")
    def test_tuned_unchanged(self):
        model = MODEL.with_name("million-baseline.nnue")
        cases = [chess.Board(fen) for fen in CASES]
        def results(exe):
            return [(move, lines) for _, move, _, lines in run(model, "tuned", cases, "go nodes 3000", exe)]
        self.assertEqual(results(HERE / "jepa-select.exe"), results(ENGINE))


if __name__ == "__main__":
    unittest.main()
