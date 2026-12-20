"""Check the JEPA-first native build against the eight concept rows alone.

Run .venv/Scripts/python.exe engine/test_first.py after engine/build.ps1 -First.
"""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_engine import CASES, HERE, PREDICTOR, chess, embed, flex_horizon, forecast, np, unpack


ENGINE = HERE / "JEPA-first.exe"
MODEL = HERE.parent / "models" / "JEPA-first.nnue"
SHAPES = [(768, 256), (256,), (9, 512), (9,)]
FACTORS = np.array([40, 1, 2, 1])
HORIZONS = (4, 6, 8)


def uci(commands, exe=ENGINE):
    return subprocess.run([str(exe)], input="\n".join([*commands, "quit", ""]),
                          capture_output=True, text=True, timeout=20, check=True).stdout


class First(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.probe = Path(tmp.name) / "probe model.nnue"
        rng = np.random.default_rng(129)
        weights = [rng.normal(0, .04, shape).astype("<f4") for shape in SHAPES]
        weights[1] += .15
        weights[2] *= .2
        weights[3] += .5
        for layer in weights[2:]:
            layer[0] = FACTORS @ (layer[1::2] - layer[2::2])
        np.concatenate([w.ravel() for w in weights]).tofile(cls.probe)
        rng.normal(0, .04, 66112 * 3).astype("<f4").tofile(str(cls.probe) + ".pred")

    def check_readout(self, board, weights, heads, horizon, result):
        z = embed(board, weights, board.turn)
        i = HORIZONS.index(horizon) * 4
        self.assertEqual(result["horizon"], horizon)
        for label, x in [("current", z), ("forecast", forecast(z, heads[i:i+4]))]:
            # Ignore the exported value row. Only the side-specific concept rows
            # should contribute to the score in the native engine.
            sides = (weights[2][1:] @ x + weights[3][1:]).reshape(4, 2)
            if not board.turn:
                sides = sides[:, ::-1]
            terms = (sides[:, 0] - sides[:, 1]) * FACTORS * 100
            reported = sides * np.array([40, 100, 100, 100])[:, None]
            np.testing.assert_allclose(result[label], reported, atol=.002)
            np.testing.assert_allclose(result[label + "TermsCp"], terms, atol=.01)
            self.assertAlmostEqual(result[label + "Cp"], np.clip(terms.sum(), -20000, 20000), delta=.51)

    def check_model(self, model):
        weights = unpack(model, SHAPES)
        heads = unpack(str(model) + ".pred", PREDICTOR * 3)
        cases = [chess.Board(fen) for fen in CASES]
        mate = chess.Board()
        mate.push_san("f3")
        mate.push_san("e5")
        mate.push_san("g4")
        cases.append(mate)
        board = chess.Board()
        rng = np.random.default_rng(66)
        for _ in range(40):
            if board.is_game_over():
                break
            moves = list(board.legal_moves)
            board.push(moves[rng.integers(len(moves))])
            cases.append(board.copy())
        self.assertEqual({flex_horizon(b, HORIZONS) for b in cases}, set(HORIZONS))
        for mode in ["tuned", "foresight"]:
            commands = [f"setoption name Model value {model}", f"setoption name Mode value {mode}"]
            for b in cases:
                commands.extend(["position fen " + b.fen(), "eval", "go nodes 2000", "ucinewgame"])
            output = uci(commands)
            self.assertNotIn("ERROR", output)
            lines = output.splitlines()
            for prefix in ["eval ", "info string jepa ", "bestmove "]:
                self.assertEqual(sum(line.startswith(prefix) for line in lines), len(cases))
            scores = [block.split("info depth ")[-1].splitlines()[0] for block in output.split("bestmove ")[:-1]]
            for b, last, row, evaluation, move in zip(
                cases,
                scores,
                (json.loads(line[17:]) for line in lines if line.startswith("info string jepa ")),
                (int(line[5:]) for line in lines if line.startswith("eval ")),
                (line[9:] for line in lines if line.startswith("bestmove ")),
            ):
                with self.subTest(fen=b.fen(), mode=mode):
                    horizon = flex_horizon(b, HORIZONS)
                    self.assertEqual(row["mode"], mode)
                    self.check_readout(b, weights, heads, horizon, row)
                    self.assertEqual(evaluation * (1 if b.turn else -1), row["currentCp"])
                    chosen = row["chosen"]
                    self.assertEqual(chosen["move"], move)
                    self.assertEqual(chosen["originPly"], 1)
                    child = b.copy()
                    child.push_uci(move)
                    self.check_readout(child, weights, heads, horizon, chosen)
                    if mode == "tuned":
                        self.assertNotIn("forecastBiasCp", row)
                        self.assertEqual(row["predictions"], 0)
                    else:
                        self.assertEqual(row["predictions"], b.legal_moves.count())
                        delta = chosen["forecastCp"] - chosen["currentCp"]
                        self.assertEqual(row["forecastDeltaCp"], delta)
                        skip = last.startswith("0 ") or "score mate " in last or child.is_game_over()
                        bias = 0 if skip else np.clip(int(delta / 12), -16, 16)
                        self.assertEqual(row["forecastBiasCp"], bias)

    def test_probe(self):
        self.check_model(self.probe)

    def test_forecast_can_change_the_move(self):
        # All first moves are quiet. From Black's view the e4 pawn is worth
        # +5 cp to White, while d4 produces a +400 cp White forecast only.
        model = self.probe.parent / "counterfactual.nnue"
        features, bias, rows, intercepts = [np.zeros(s, "<f4") for s in SHAPES]
        features[384 + (chess.E4 ^ 56), 0] = 1
        features[384 + (chess.D4 ^ 56), 1] = 1
        rows[2, 0], rows[2, 2] = .00125, .1
        rows[0] = -40 * rows[2]
        np.concatenate([a.ravel() for a in (features, bias, rows, intercepts)]).tofile(model)
        heads = [np.zeros(s, "<f4") for s in PREDICTOR * 3]
        heads[8][0, 1] = heads[10][2, 0] = 1  # 8-ply head
        np.concatenate([a.ravel() for a in heads]).tofile(str(model) + ".pred")
        for mode, move, score in [("tuned", "e2e4", 5), ("foresight", "d2d4", 16)]:
            output = uci([f"setoption name Model value {model}", f"setoption name Mode value {mode}",
                          "position startpos", "go depth 1", "ucinewgame"])
            self.assertIn(f"bestmove {move}", output)
            self.assertIn(f"score cp {score} ", output)

    @unittest.skipUnless(MODEL.exists(), "no trained JEPA-first model yet")
    def test_trained(self):
        self.check_model(MODEL)

    def test_defaults(self):
        package = self.probe.parent / "standalone"
        package.mkdir()
        exe = package / ENGINE.name
        shutil.copyfile(ENGINE, exe)
        for folder in [package.parent / "models", package]:
            folder.mkdir(exist_ok=True)
            for suffix in ["", ".pred"]:
                shutil.copyfile(str(self.probe) + suffix, folder / (MODEL.name + suffix))
            output = uci(["uci", "position startpos", "go depth 2", "ucinewgame"], exe)
            self.assertIn("option name Model type string default " + str(folder / MODEL.name), output)
            self.assertIn('"mode":"foresight"', output)
            self.assertNotIn("ERROR", output)

    def test_reject_invalid_models(self):
        bad = self.probe.parent / "invalid.nnue"
        raw = np.fromfile(self.probe, dtype="<f4")
        raw.tofile(bad)
        command = [f"setoption name Model value {bad}"]
        self.assertIn("ERROR Missing or invalid flex predictors", uci(command))
        raw[-9] += .01
        raw.tofile(bad)
        self.assertIn("ERROR Expected JEPA-first concept weights", uci(command))
        self.assertIn("ERROR expected tuned or foresight", uci(["setoption name Mode value plain"]))


if __name__ == "__main__":
    unittest.main()
