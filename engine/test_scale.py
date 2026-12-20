"""Parity checks for independent -Large and -Focus200 research builds."""
import json
from pathlib import Path
import tempfile
import unittest

from test_engine import CASES, HERE, chess, embed, forecast, np, readout, score, unpack
from test_first import SHAPES, uci
from test_policy import HEAD, run

LARGE = HERE / "jepa-large.exe"
FOCUS = HERE / "jepa-focus200.exe"
MODELS = HERE.parent / "models/scale"
NETWORK = [(768, 456), (456,), (9, 912), (9,)]
PREDICTOR = [(64, 912), (64,), (912, 64), (912,)]
POLICY = [(200, 512), (200,), (128, 200), (128,)]
BOARDS = [chess.Board(fen) for fen in CASES]


def save(path, arrays):
    np.concatenate([a.ravel() for a in arrays]).astype("<f4").tofile(path)


class TestScale(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.tmp = Path(scratch.name)

    def check_large(self, model):
        weights = unpack(model, NETWORK)
        pred = Path(str(model) + ".pred")
        predictor = unpack(pred, PREDICTOR) if pred.is_file() else None
        commands = [f"setoption name Model value {model}", "setoption name Mode value tuned"]
        for b in BOARDS:
            commands.extend(["position fen " + b.fen(), "eval", "go nodes 2000", "ucinewgame"])
        output = uci(commands, LARGE)
        self.assertNotIn("ERROR", output)
        blocks = output.split("bestmove ")
        self.assertEqual(len(blocks), len(BOARDS)+1)
        for b, block, following in zip(BOARDS, blocks, blocks[1:]):
            b.parse_uci(following.splitlines()[0])
            evaluation = int(block.split("eval ")[1].splitlines()[0])
            row = json.loads(block.split("info string jepa ")[1])
            sign = 1 if b.turn else -1
            z = embed(b, weights, b.turn)
            neural, rules, total = row["blendCp"]
            self.assertEqual(row["mode"], "tuned")
            self.assertEqual(row["predictions"], 0)
            self.assertAlmostEqual(neural, sign * np.clip(score(z, weights)[0]*100, -20000, 20000), delta=.505)
            self.assertEqual(total, int((neural+rules)/2))
            self.assertEqual(evaluation, sign*total)
            np.testing.assert_allclose(row["current"], readout(z, weights, b.turn), atol=.051)
            if predictor:
                np.testing.assert_allclose(row["forecast"], readout(forecast(z, predictor), weights, b.turn), atol=.051)
                self.assertEqual(row["horizon"], 4)
            else:
                self.assertNotIn("forecast", row)

    def check_policy(self, model):
        weights = unpack(model, SHAPES)
        heads = unpack(str(model) + ".policy", POLICY*2)
        for i, mode in enumerate(["policy", "directpolicy"]):
            w, bias, out, offset = heads[4*i:4*i+4]
            for b, move, row, _ in run(model, mode, BOARDS, "go nodes 2000", FOCUS):
                if b.is_check():
                    continue
                self.assertGreater(row["policyCalls"], 0)
                logits = out @ np.maximum(0, w @ embed(b, weights, b.turn) + bias) + offset
                flip = 0 if b.turn else 56
                self.assertAlmostEqual(row["policyFrom"], logits[move.from_square^flip], delta=.0003)
                self.assertAlmostEqual(row["policyTo"], logits[64+(move.to_square^flip)], delta=.0003)

    def test_random(self):
        rng = np.random.default_rng(456)
        def random_weights(shapes):
            return [rng.normal(0, .04, shape) for shape in shapes]
        large = self.tmp / "random large.nnue"
        save(large, random_weights(NETWORK))
        self.check_large(large)
        save(str(large) + ".pred", random_weights(PREDICTOR))
        self.check_large(large)
        narrow = self.tmp / "random focus.nnue"
        save(narrow, random_weights(SHAPES))
        save(str(narrow) + ".policy", random_weights(POLICY*2))
        self.check_policy(narrow)
        self.assertIn("ERROR Model not loaded", uci([f"setoption name Model value {narrow}"], LARGE))
        self.assertIn("ERROR Model not loaded", uci([f"setoption name Model value {large}"], FOCUS))

    def test_zero_extended_searches(self):
        # Extending the small models by zeros must preserve every search step.
        src = MODELS.parent / "JEPA-policy.nnue"
        features, bias, rows, intercept = unpack(src, SHAPES)
        large = self.tmp / "padded large.nnue"
        save(large, [np.pad(features, ((0,0),(0,200))), np.pad(bias, (0,200)),
                     np.pad(rows.reshape(9,2,256), ((0,0),(0,0),(0,200))), intercept])
        focus = self.tmp / "padded focus.nnue"
        focus.write_bytes(src.read_bytes())
        layers = unpack(str(src)+".policy", HEAD*2)
        expanded = []
        for i in (0, 4):
            w, b, out, v = layers[i:i+4]
            expanded.extend([np.pad(w, ((0,168),(0,0))), np.pad(b, (0,168)), np.pad(out, ((0,0),(0,168))), v])
        save(str(focus) + ".policy", expanded)
        for mode, small, big, model in [("tuned", "jepa.exe", LARGE, large),
                                        ("policy", "jepa-focus.exe", FOCUS, focus),
                                        ("directpolicy", "jepa-focus.exe", FOCUS, focus)]:
            def trace(path, engine):
                return [(move, lines) for _, move, _, lines in run(path, mode, BOARDS, "go nodes 3000", engine)]
            self.assertEqual(trace(src, HERE/small), trace(model, big))

    def test_exported(self):
        large = list(MODELS.glob("large-*.nnue"))
        heads = list(MODELS.glob("*.nnue.policy"))
        if not large and not heads:
            self.skipTest("training exports not available")
        for path in large:
            with self.subTest(model=path.name):
                self.check_large(path)
                # The training-only predictor is deliberately not autoloaded.
                # Exercise the optional analysis format in a temporary copy.
                trained = path.with_suffix(".predictor")
                if trained.exists():
                    probe = self.tmp / path.name
                    probe.write_bytes(path.read_bytes())
                    Path(str(probe) + ".pred").write_bytes(trained.read_bytes())
                    self.check_large(probe)
        for path in heads:
            if path.stat().st_size == 1026624:
                with self.subTest(model=path.name):
                    self.check_policy(path.with_suffix(""))


if __name__ == "__main__":
    unittest.main()
