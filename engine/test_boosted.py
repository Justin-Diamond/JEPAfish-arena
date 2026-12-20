"""Verify native JEPA Boosted and its two controls with independent formulas.

Run .venv/Scripts/python.exe engine/test_boosted.py after engine/build.ps1 -Boosted.
"""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from test_engine import CASES, HERE, chess, embed, np, unpack
from test_first import SHAPES, uci

sys.path.insert(0, str(HERE.parent))
from training.prepare import encode


ENGINE = HERE / "JEPA-Boosted.exe"
MODEL = HERE.parent / "models" / "JEPA-Boosted.nnue"
BASE = MODEL.with_name("baseline.nnue")
HEAD = [(16, 512), (16,), (16,), (1,)]
SIDECAR = [*HEAD, (512, 16), (512,), *HEAD, (8,), (8,)]
MODES = ("tuned", "boosted", "present")


def positional(board):
    result = 0
    for sq, piece in board.piece_map().items():
        rank = chess.square_rank(sq) if piece.color else 7 - chess.square_rank(sq)
        center = 14 - abs(2 * chess.square_file(sq) - 7) - abs(2 * rank - 7)
        scores = [0, 100 + rank**2 * 2 + center, 320 + 5 * center, 330 + 2 * center,
                  500 + 20 * (rank == 6), 900, center * (4 if board.occupied.bit_count() < 14 else -3)]
        result += scores[piece.piece_type] * (1 if piece.color else -1)
    return result


def show(v, sign):
    sides = v.reshape(4, 2)[:, ::sign]
    return sides * np.array([40, 100, 100, 100])[:, None]


def samples():
    rng = np.random.default_rng(154)
    cases = [chess.Board(fen) for fen in CASES]
    board = chess.Board()
    for _ in range(56):
        moves = list(board.legal_moves)
        if board.is_game_over():
            break
        board.push(moves[rng.integers(len(moves))])
        cases.append(board.copy())
    return cases


class Boosted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.probe = Path(tmp.name) / "synthetic probe.nnue"
        rng = np.random.default_rng(391)
        cls.weights = [rng.normal(0, .05, shape) for shape in SHAPES]
        cls.weights[1] += .25
        cls.weights[2] *= .4
        cls.weights[3] += .4
        data = [rng.normal(0, .15, shape) for shape in SIDECAR]
        data[10] *= 10
        # Fold a nontrivial forecast contribution into the 16-d hidden
        # readout. The independent test below also reconstructs all 512 outputs.
        row = data[10] @ cls.weights[2][1:]
        data[2] = row @ data[4]
        data[3][0] = row @ data[5] + data[10] @ cls.weights[3][1:]
        for path, arrays in [(cls.probe, cls.weights), (str(cls.probe) + ".boost", data)]:
            np.concatenate([v.ravel() for v in arrays]).astype("<f4").tofile(path)

    def check_model(self, model):
        weights = unpack(model, SHAPES)
        data = unpack(str(model) + ".boost", SIDECAR)
        cases = samples()
        for mode in MODES:
            commands = [f"setoption name Model value {model}", f"setoption name Mode value {mode}"]
            for b in cases:
                commands.extend(["position fen " + b.fen(), "eval", "go nodes 1200", "ucinewgame"])
            output = uci(commands, ENGINE)
            self.assertNotIn("ERROR", output)
            blocks = output.split("bestmove ")[:-1]
            self.assertEqual(len(blocks), len(cases))
            for b, block in zip(cases, blocks):
                with self.subTest(mode=mode, fen=b.fen()):
                    row = json.loads(block.split("info string jepa ")[1])
                    evaluation = int(block.split("eval ")[1].splitlines()[0])
                    self.assertEqual(row["mode"], mode)
                    for key in ("blendCp", "forecastBiasCp", "forecastDeltaCp"):
                        self.assertNotIn(key, row)
                    self.assertEqual(row["predictions"], 0)
                    self.assertEqual(row["corrections"] > 0, mode != "tuned")
                    sign = 1 if b.turn else -1
                    z = embed(b, weights, b.turn)
                    nn = weights[2] @ z + weights[3]
                    labels = np.array(encode(b)[1]).reshape(4, 2)[:, ::sign].ravel()
                    np.testing.assert_allclose(row["current"], show(nn[1:], sign), atol=.002)
                    np.testing.assert_allclose(row["deterministic"], show(labels, sign), atol=.002)
                    self.assertAlmostEqual(row["baseCp"], sign * nn[0] * 100, delta=.501)
                    self.assertEqual(row["rulesCp"], positional(b))
                    if mode == "tuned":
                        self.assertEqual(row["correctionCp"], 0)
                    else:
                        start = 0 if mode == "boosted" else 6
                        w, bias, folded, intercept = data[start:start+4]
                        gap = data[10 if mode == "boosted" else 11]
                        h = np.maximum(w @ z + bias, 0)
                        raw = folded @ h + intercept[0] + gap @ (weights[2][1:] @ z - labels)
                        self.assertAlmostEqual(row["correctionCp"], np.clip(sign * raw * 100, -100, 100), delta=.501)
                    if mode == "boosted":
                        future = z + data[4] @ h + data[5]
                        forecast = weights[2][1:] @ future + weights[3][1:]
                        terms = sign * 100 * (gap * (forecast - labels)).reshape(4, 2).sum(axis=1)
                        np.testing.assert_allclose(row["forecast"], show(forecast, sign), atol=.002)
                        np.testing.assert_allclose(row["gapTermsCp"], terms, atol=.005)
                        self.assertAlmostEqual(row["correctionCp"], np.clip(terms.sum(), -100, 100), delta=.502)
                        self.assertEqual(row["horizon"], 6)
                    else:
                        for key in ("forecast", "horizon", "gapTermsCp"):
                            self.assertNotIn(key, row)
                    expected = int((row["baseCp"] + row["correctionCp"] + row["rulesCp"]) / 2)
                    self.assertEqual(row["staticCp"], expected)
                    self.assertEqual(sign * evaluation, expected)

    def test_probe(self):
        self.check_model(self.probe)

    def test_corrections_drive_search(self):
        # Every opening move is quiet. Exact material is 39 on both sides.
        # Set the two corrections to reward distinct pawn pushes at ply one.
        model = self.probe.parent / "forced.nnue"
        features, bias, rows, intercepts = [np.zeros(s, "<f4") for s in SHAPES]
        features[384 + (chess.D4 ^ 56), 0] = 1
        features[384 + (chess.E4 ^ 56), 1] = 1
        rows[1, 2] = -1
        intercepts[1] = 39 / 40
        sidecar = [np.zeros(s, "<f4") for s in SIDECAR]
        sidecar[0][0, 0] = sidecar[6][0, 1] = 1
        sidecar[4][2, 0] = 1
        sidecar[2][0] = sidecar[8][0] = -1
        sidecar[3][0] = sidecar[9][0] = 39 / 40
        sidecar[10][0] = sidecar[11][0] = 1
        np.concatenate([a.ravel() for a in (features, bias, rows, intercepts)]).tofile(model)
        np.concatenate([a.ravel() for a in sidecar]).tofile(str(model) + ".boost")
        for mode, expected in [("boosted", ["d2d4"]), ("present", ["e2e4"]), ("tuned", ["b1c3", "g1f3"])]:
            output = uci([f"setoption name Model value {model}", f"setoption name Mode value {mode}",
                          "position startpos", "go depth 1", "ucinewgame"], ENGINE)
            move = output.split("bestmove ")[1].strip()
            self.assertIn(move, expected)
            board = chess.Board()
            board.push_uci(move)
            cp = int((positional(board) + (0 if mode == "tuned" else 100)) / 2)
            self.assertIn(f"score cp {cp} ", output)

    @unittest.skipUnless(MODEL.exists(), "no trained model yet")
    def test_trained(self):
        self.assertEqual(MODEL.read_bytes(), BASE.read_bytes())
        self.check_model(MODEL)

    @unittest.skipUnless(MODEL.exists() and (HERE.parent / "runs/boosted/present.predictor").exists(),
                         "unfolded training checkpoints not available")
    def test_folded_readouts(self):
        weights = unpack(MODEL, SHAPES)
        data = unpack(str(MODEL) + ".boost", SIDECAR)
        for mode, offset, gap in [("boosted", 0, data[10]), ("present", 6, data[11])]:
            path = HERE.parent / "runs/boosted" / (mode + ".predictor")
            w, b, output, bias = unpack(path, [(16, 512), (16,), (512, 16), (512,)])
            np.testing.assert_array_equal(data[offset], w)
            np.testing.assert_array_equal(data[offset + 1], b)
            row = gap @ weights[2][1:]
            np.testing.assert_allclose(data[offset + 2], row @ output, atol=.00001)
            self.assertAlmostEqual(data[offset + 3][0], gap @ weights[3][1:] + row @ bias, delta=.00001)

    def test_defaults_and_validation(self):
        package = self.probe.parent / "standalone"
        package.mkdir()
        exe = package / ENGINE.name
        shutil.copyfile(ENGINE, exe)
        for folder in [package.parent / "models", package]:
            folder.mkdir(exist_ok=True)
            for suffix in ["", ".boost"]:
                shutil.copyfile(str(self.probe) + suffix, folder / (MODEL.name + suffix))
            output = uci(["uci", "position startpos", "go depth 1", "ucinewgame"], exe)
            self.assertIn("option name Model type string default " + str(folder / MODEL.name), output)
            self.assertIn('"mode":"boosted"', output)
            self.assertNotIn("ERROR", output)
        bad = self.probe.parent / "invalid.nnue"
        shutil.copyfile(self.probe, bad)
        for size in [0, 100616, 100681]:
            Path(str(bad) + ".boost").write_bytes(bytes(size))
            self.assertIn("ERROR Missing or invalid", uci([f"setoption name Model value {bad}"], exe))
        self.assertIn("ERROR expected tuned", uci(["setoption name Mode value foresight"], exe))

    @unittest.skipUnless((HERE / "jepa-variants.exe").exists(), "no research build")
    def test_tuned_control_parity(self):
        def searches(exe):
            commands = [f"setoption name Model value {self.probe}", "setoption name Mode value tuned"]
            for fen in CASES:
                commands.extend(["position fen " + fen, "eval", "go nodes 3000", "ucinewgame"])
            lines = uci(commands, exe).splitlines()
            self.assertEqual(sum(line.startswith("bestmove ") for line in lines), len(CASES))
            return [line.split(" nps ")[0] for line in lines if line.startswith(("bestmove ", "info depth ", "eval "))]
        self.assertEqual(searches(ENGINE), searches(HERE / "jepa-variants.exe"))


if __name__ == "__main__":
    unittest.main()
