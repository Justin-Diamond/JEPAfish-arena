"""Check the eight signed predictions and their folded move-ordering equivalent."""
from pathlib import Path
import tempfile
import unittest

from test_engine import HERE, embed, np, unpack
from test_first import SHAPES, uci
from test_policy import HEAD, run
from test_scale import BOARDS, MODELS, save


DELTA = HERE / "jepa-delta.exe"
FOCUS = HERE / "jepa-focus.exe"
LAYERS = [(32, 512), (32,), (8, 32), (8,), (128, 8), (128,)]


class TestDelta(unittest.TestCase):
    def check(self, explicit, folded):
        self.assertEqual(explicit.read_bytes(), folded.read_bytes())
        network = unpack(explicit, SHAPES)
        w, b, d, intercept, move, bias = unpack(str(explicit) + ".policy", LAYERS)
        fw, fb, out, offset = unpack(str(folded) + ".policy", HEAD*2)[:4]
        np.testing.assert_array_equal(fw, w)
        np.testing.assert_array_equal(fb, b)
        np.testing.assert_allclose(out, move @ d, atol=.00005)
        np.testing.assert_allclose(offset, move @ intercept + bias, atol=.00005)
        for mode in ("tuned", "policy"):
            left = run(explicit, mode, BOARDS, "go nodes 3000", DELTA)
            right = run(folded, mode, BOARDS, "go nodes 3000", FOCUS)
            for (board, a, row, lines), (_, other, ref, ref_lines) in zip(left, right):
                self.assertEqual(row["blendCp"], ref["blendCp"])
                self.assertEqual(row["predictions"], 0)
                self.assertNotIn("forecastBiasCp", row)
                if mode == "tuned":
                    self.assertEqual(row["policyCalls"], 0)
                    self.assertNotIn("policyDelta", row)
                elif not board.is_check():
                    h = np.maximum(w @ embed(board, network, board.turn) + b, 0)
                    expected = d @ h + intercept
                    np.testing.assert_allclose(row["policyDelta"], expected, atol=.00001)
                    logits = move @ expected + bias
                    np.testing.assert_allclose(out @ h + offset, logits, atol=.0001)
                    flip = 0 if board.turn else 56
                    for choice, telemetry in [(a, row), (other, ref)]:
                        self.assertAlmostEqual(telemetry["policyFrom"], logits[choice.from_square^flip], delta=.0002)
                        self.assertAlmostEqual(telemetry["policyTo"], logits[64+(choice.to_square^flip)], delta=.0002)
                self.assertEqual(a, other)
                self.assertEqual(lines, ref_lines)

    def test_random(self):
        with tempfile.TemporaryDirectory() as folder:
            left = Path(folder) / "delta.nnue"
            right = Path(folder) / "folded.nnue"
            rng = np.random.default_rng(618)
            save(left, [rng.normal(0,.025,s) for s in SHAPES])
            right.write_bytes(left.read_bytes())
            w, b, d, i, m, bias = [rng.normal(0,.05,s) for s in LAYERS]
            save(str(left)+".policy", [w,b,d,i,m,bias])
            save(str(right)+".policy", [w,b,m@d,m@i+bias]*2)
            self.check(left, right)
            self.assertIn("ERROR Invalid policy weights", uci([f"setoption name Model value {right}"], DELTA))
            self.assertIn("ERROR unknown mode", uci(["setoption name Mode value directpolicy"], DELTA))

    @unittest.skipUnless((MODELS / "fold6.nnue.policy").exists(), "training exports unavailable")
    def test_exported(self):
        self.check(MODELS / "delta6.nnue", MODELS / "fold6.nnue")


if __name__ == "__main__":
    unittest.main()
