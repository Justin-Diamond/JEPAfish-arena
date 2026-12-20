"""Check the CNN orderer with independent dense inference and local bench startup."""
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

from test_engine import HERE, chess, np
from test_first import uci
from test_policy import run
from test_scale import BOARDS
from test_wide import shapes

ROOT = HERE.parent
ENGINE = HERE / "jepa-horizon.exe"
MODEL = ROOT / "models/horizon/cnn712.nnue"
BASE = ROOT / "models/scale/medium-free.nnue"
BLOCK = [(64, 712), (64,), (128, 64), (128,)]
SHAPES = shapes(712) + BLOCK*2
HORIZONS = {"policy": 6.5, "six": 6, "seven": 7}


def priorities(path, boards):
    blob = Path(str(path) + ".policy").read_bytes()
    assert blob[:8] == b"JPHORIZ1" and len(blob) == 1527148
    fields = np.frombuffer(blob, "<f4", offset=8).astype(np.float64)
    arrays = []
    for shape in SHAPES:
        n = np.prod(shape)
        arrays.append(fields[:n].reshape(shape))
        fields = fields[n:]
    assert not fields.size
    x = np.zeros((len(boards), 12, 8, 8))
    for i, board in enumerate(boards):
        for sq, piece in board.piece_map().items():
            plane = piece.piece_type - 1 + 6*(piece.color != board.turn)
            y, col = divmod(sq if board.turn else sq ^ 56, 8)
            x[i, plane, y, col] = 1
    for stage in (0, 1):
        w, b = arrays[stage*2:stage*2+2]
        padded = np.pad(x, ((0,0),(0,0),(1,1),(1,1)))
        patches = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(2, 3))
        step = stage + 1
        x = np.einsum("bcryij,ocij->bory", patches[:, :, ::step, ::step], w, optimize=True)
        x = np.maximum(x + b[None, :, None, None], 0)
    mix, b, dense, bias = arrays[4:8]
    x = np.maximum(np.einsum("bcry,oc->bory", x, mix) + b[None, :, None, None], 0)
    z = np.clip(x.reshape(len(boards), 352) @ dense.T + bias, 0, 1)
    result = {}
    for mode, first in [("six",10), ("seven",14)]:
        w, b, out, c = arrays[first:first+4]
        result[mode] = np.maximum(z @ w.T + b, 0) @ out.T + c
    result["policy"] = (result["six"] + result["seven"]) / 2
    return result


class Horizon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.probe = Path(tmp.name) / "random horizon.nnue"
        cls.probe.write_bytes(BASE.read_bytes())
        rng = np.random.default_rng(6712)
        arrays = [rng.normal(0,.1, shape).astype("<f4") for shape in SHAPES]
        Path(str(cls.probe)+".policy").write_bytes(b"JPHORIZ1"+b"".join(a.tobytes() for a in arrays))

    def check(self, model):
        scores = priorities(model, BOARDS)
        off = list(run(model, "tuned", BOARDS, "go nodes 2000", ENGINE))
        control = list(run(model, "tuned", BOARDS, "go nodes 2000", HERE / "jepa-712.exe"))
        for (_, move, row, lines), (_, other, _, other_lines) in zip(off,control):
            self.assertEqual((move, lines), (other, other_lines))
            self.assertEqual(row["policyCalls"], 0)
            self.assertNotIn("policyHorizon", row)
        for mode, length in HORIZONS.items():
            for i, (board, move, row, _) in enumerate(run(model, mode, BOARDS, "go nodes 2000", ENGINE)):
                self.assertEqual(row["mode"], mode)
                self.assertEqual(row["policyHorizon"], length)
                self.assertEqual(row["blendCp"], off[i][2]["blendCp"])
                self.assertEqual(row["predictions"], 0)
                self.assertNotIn("forecastBiasCp", row)
                if board.is_check():
                    self.assertNotIn("policyFrom", row)
                    continue
                flip = 0 if board.turn else 56
                self.assertAlmostEqual(row["policyFrom"], scores[mode][i, move.from_square^flip], delta=.0005)
                self.assertAlmostEqual(row["policyTo"], scores[mode][i, 64+(move.to_square^flip)], delta=.0005)

    def test_random(self):
        self.check(self.probe)

    def test_gate(self):
        for depth in (1, 4, 5):
            row = next(run(self.probe, "policy", [chess.Board()], f"go depth {depth}", ENGINE))[2]
            self.assertGreater(row["policyMoves"], 0)
            if depth<5:
                self.assertEqual(row["policyCalls"], 1)
            else:
                self.assertGreater(row["policyCalls"], 1)
        response = uci([f"setoption name Model value {BASE}", "setoption name Mode value six",
                        "position startpos", "go depth 1", "ucinewgame"], ENGINE)
        self.assertIn("ERROR Policy not loaded", response)

    def test_bench_startup(self):
        sys.path.insert(0,str(ROOT / "bench"))
        try:
            import run as bench
            import chess.engine
            for first, second in [("policy","tuned"), ("six","seven")]:
                model = MODEL if Path(str(MODEL)+".policy").is_file() else self.probe
                args = SimpleNamespace(engine=ENGINE, dev_model=model, base_model=model,
                                       book=ROOT/"bench/combined.txt", hash=16, dev_mode=first, base_mode=second)
                with ExitStack() as stack:
                    players, hashes = bench.start_players(args, stack)
                    for side, mode in [("dev",first), ("base",second)]:
                        self.assertIn(side+"_policy", hashes)
                        board = chess.Board()
                        sample = players[side].play(board, chess.engine.Limit(nodes=1000), info=chess.engine.INFO_ALL)
                        row = bench.report(board, sample.move, sample.info)
                        self.assertEqual(row["mode"], mode)
                        self.assertEqual(row.get("policyHorizon"), HORIZONS.get(mode))
                        self.assertEqual(row["policyCalls"]>0, mode!="tuned")
        finally:
            sys.path.pop(0)

    @unittest.skipUnless(Path(str(MODEL)+".policy").exists(), "training export unavailable")
    def test_exported(self):
        self.check(MODEL)


if __name__=="__main__":
    unittest.main()
