"""Verify both wide native formats against dense, channel-major NumPy."""
import json
from pathlib import Path
import tempfile
import unittest

from test_conv import HERE, boards, chess, np
from test_engine import CASES
from test_first import uci
from test_boosted import positional

ENGINE = HERE / "jepa-wide.exe"
MODELS = HERE.parent / "models/conv-wide"
FORMATS = {b"JPWIDE01": 512, b"JPWIDE02": 544}


def shapes(width):
    return [(16, 12, 3, 3), (16,), (86, 16, 3, 3), (86,), (22, 86), (22,),
            (width, 352), (width,), (9, width), (9,)]


def reference(positions, model):
    data = model.read_bytes()
    width = FORMATS[data[:8]]
    source = np.frombuffer(data, dtype="<f4", offset=8).astype(np.float64)
    layers = []
    for shape in shapes(width):
        size = np.prod(shape)
        layers.append(source[:size].reshape(shape))
        source = source[size:]
    assert source.size == 0
    w1, b1, w2, b2, w3, b3, dense, b4, readout, bias = layers
    x = np.zeros((len(positions), 12, 8, 8))
    for i, b in enumerate(positions):
        for sq, piece in b.piece_map().items():
            rank, file = divmod(sq if b.turn else sq ^ 56, 8)
            channel = piece.piece_type - 1 + 6 * (piece.color != b.turn)
            x[i, channel, rank, file] = 1

    def convolution(x, w, bias, stride):
        padded = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)))
        patches = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(2, 3))
        z = np.einsum("bcryij,ocij->bory", patches[:, :, ::stride, ::stride], w, optimize=True)
        return np.maximum(0, z + bias[None, :, None, None])

    x = convolution(x, w1, b1, 1)
    x = convolution(x, w2, b2, 2)
    x = np.einsum("bcry,oc->bory", x, w3, optimize=True)
    x = np.maximum(0, x + b3[None, :, None, None])
    z = (x.reshape(-1, 352) @ dense.T + b4).clip(0, 1)
    return z @ readout.T + bias


class Wide(unittest.TestCase):
    def check(self, path):
        positions = [chess.Board(fen) for fen in CASES] + list(boards())
        expected = reference(positions, path)
        commands = [f"setoption name EvalFile value {path}"]
        for mode in ("conv", "blended"):
            commands.append("setoption name Mode value " + mode)
            for b in positions:
                commands.extend(["position fen " + b.fen(), "eval"])
            for b in positions[:12]:
                commands.extend(["position fen " + b.fen(), "go nodes 2", "position startpos"])
            commands.extend(["position startpos moves f2f3 e7e5 g2g4", "go depth 1", "ucinewgame"])
        output = uci(commands, ENGINE)
        self.assertNotIn("ERROR", output)
        self.assertEqual(output.count("bestmove d8h4"), 2)
        values = [int(line[5:]) for line in output.splitlines() if line.startswith("eval ")]
        self.assertEqual(len(values), 2 * len(positions))
        neural, blended = np.array(values).reshape(2, -1)
        rules = np.array([positional(b) * (1 if b.turn else -1) for b in positions])
        np.testing.assert_allclose(neural, (100 * expected[:, 0]).clip(-20000, 20000), atol=.506, rtol=0)
        np.testing.assert_array_equal(blended, np.trunc((neural + rules) / 2))
        reports = [json.loads(line[17:]) for line in output.splitlines() if line.startswith("info string jepa ")]
        self.assertEqual(len(reports), 26)
        for i, row in enumerate(reports):
            j = i % 13
            if j == 12:
                continue
            self.assertEqual(row["mode"], "conv" if i < 13 else "blended")
            self.assertEqual(row["neuralCp"], neural[j])
            self.assertEqual(row["rulesCp"], rules[j])
            self.assertEqual(row["evalCp"], (neural if i < 13 else blended)[j])
            concepts = expected[j, 1:].reshape(4, 2)[:, ::1 if positions[j].turn else -1]
            np.testing.assert_allclose(row["current"], concepts * np.array([40, 100, 100, 100])[:, None],
                                       atol=.012, rtol=0)

    def test_generated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dense random.jpc"
            for magic, width in FORMATS.items():
                with self.subTest(width=width):
                    rng = np.random.default_rng(165)
                    arrays = [rng.normal(0, .19, shape).astype("<f4") for shape in shapes(width)]
                    arrays[7] += .5
                    path.write_bytes(magic + b"".join(a.tobytes() for a in arrays))
                    self.check(path)

    @unittest.skipUnless((MODELS / "jepa.jpc").exists(), "no trained model")
    def test_trained(self):
        for path in sorted(MODELS.glob("*.jpc")):
            with self.subTest(model=path.name):
                self.check(path)

    def test_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.jpc"
            for magic, size in [(b"JPWIDE02", 805932), (b"JPWIDE01", 852268), (b"JPCONV01", 805932)]:
                path.write_bytes(magic + bytes(size - 8))
                result = uci([f"setoption name EvalFile value {path}"], ENGINE)
                self.assertIn("ERROR Missing or invalid wide model", result)
        self.assertIn("ERROR expected conv or blended", uci(["setoption name Mode value tuned"], ENGINE))


if __name__ == "__main__":
    unittest.main()
