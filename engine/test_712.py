"""Exercise the 356 + 356 NNUE, especially the AVX boundary between views."""
import json
from pathlib import Path
import tempfile
import unittest

from test_engine import HERE, embed, forecast, np, readout, score, unpack
from test_first import SHAPES, uci
from test_policy import run
from test_scale import BOARDS, MODELS, save

ENGINE = HERE / "jepa-712.exe"
NETWORK = [(768, 356), (356,), (9, 712), (9,)]
PREDICTOR = [(64, 712), (64,), (712, 64), (712,)]


class Width712(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)

    def check(self, model):
        weights = unpack(model, NETWORK)
        path = Path(str(model)+".pred")
        predictor = unpack(path, PREDICTOR) if path.is_file() else None
        for mode in ("plain", "tuned"):
            commands = [f"setoption name Model value {model}", f"setoption name Mode value {mode}"]
            for b in BOARDS:
                commands.extend(["position fen " + b.fen(), "eval", "go nodes 1500", "ucinewgame"])
            output = uci(commands, ENGINE)
            self.assertNotIn("ERROR", output)
            blocks = output.split("bestmove ")
            self.assertEqual(len(blocks), len(BOARDS)+1)
            for b, block, following in zip(BOARDS, blocks, blocks[1:]):
                b.parse_uci(following.splitlines()[0])
                z = embed(b, weights, b.turn)
                expected = np.clip(score(z, weights)[0]*100, -20000, 20000)
                value = int(block.split("eval ")[1].splitlines()[0])
                row = json.loads(block.split("info string jepa ")[1])
                self.assertEqual(row["mode"], mode)
                self.assertEqual(row["predictions"], 0)
                if mode == "plain":
                    self.assertAlmostEqual(value, expected, delta=.505)
                else:
                    sign = 1 if b.turn else -1
                    neural, rules, total = row["blendCp"]
                    self.assertAlmostEqual(neural, sign*expected, delta=.505)
                    self.assertEqual(total, int((neural+rules)/2))
                    self.assertEqual(value, sign*total)
                np.testing.assert_allclose(row["current"], readout(z, weights, b.turn), atol=.051)
                if predictor:
                    self.assertEqual(row["horizon"], 4)
                    future = readout(forecast(z, predictor), weights, b.turn)
                    np.testing.assert_allclose(row["forecast"], future, atol=.051)
                else:
                    self.assertNotIn("forecast", row)

    def test_random_and_predictor(self):
        rng = np.random.default_rng(712)
        path = self.tmp / "random.nnue"
        save(path, [rng.normal(0, .035, shape) for shape in NETWORK])
        self.assertEqual(path.stat().st_size, 280181*4)
        self.check(path)
        save(str(path)+".pred", [rng.normal(0, .04, shape) for shape in PREDICTOR])
        self.check(path)

    def test_boundary_only(self):
        rng = np.random.default_rng(356)
        path = self.tmp / "boundary.nnue"
        f, b, w, a = [rng.normal(0, .16, shape) for shape in NETWORK]
        # Only the boundary lanes and the final four coordinates contribute.
        w[:, :352] = 0
        w[:, 360:708] = 0
        save(path, [f, b, w, a])
        self.check(path)
        self.assertIn("ERROR Model not loaded", uci([f"setoption name Model value {path}"], HERE / "jepa.exe"))

    def test_zero_extended_search(self):
        old = MODELS.parent / "JEPAfish-v1.nnue"
        features, bias, head, offset = unpack(old, SHAPES)
        new = self.tmp / "padded.nnue"
        save(new, [np.pad(features, ((0,0),(0,100))), np.pad(bias, (0,100)),
                   np.pad(head.reshape(9,2,256), ((0,0),(0,0),(0,100))), offset])
        def traces(path, engine):
            return [(move, lines) for _, move, _, lines in run(path, "tuned", BOARDS, "go nodes 3000", engine)]
        self.assertEqual(traces(new, ENGINE), traces(old, HERE / "jepa.exe"))

    def test_trained(self):
        models = list(MODELS.glob("medium-*.nnue"))
        if not models:
            self.skipTest("356-unit weights not exported")
        for model in models:
            with self.subTest(model=model.name):
                self.check(model)
                trained = model.with_suffix(".predictor")
                if trained.is_file():
                    probe = self.tmp / model.name
                    probe.write_bytes(model.read_bytes())
                    Path(str(probe)+".pred").write_bytes(trained.read_bytes())
                    self.check(probe)


if __name__ == "__main__":
    unittest.main()
