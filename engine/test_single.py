"""Numerical and search checks for the named 712 conditional predictor."""
from pathlib import Path
from collections import Counter
import io
import re
import tempfile
import unittest
import chess.pgn

from test_engine import HERE, chess, embed, np, readout, unpack
from test_first import uci
from test_policy import run
from test_712 import NETWORK, PREDICTOR, ENGINE as OFF
from test_scale import BOARDS, save

MODELS = HERE.parent / "models"
EXE = HERE / "jepa-single.exe"
BASE = MODELS / "named/named712.nnue"
CONTROL = np.tile([.125, -.125],32)
CASES = BOARDS + [chess.Board("rnbqkbnr/ppp2ppp/8/3pp3/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 3"),
                  chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")]


def horizon(b):
    caps = sum(b.is_capture(m) for m in b.legal_moves)
    if b.is_check() or any(m.promotion for m in b.legal_moves) or caps >= 4:
        return 4
    return 8 if caps < 2 else 6


def predict(x, layers, h):
    if len(layers) == 4:
        w, b, v, c = layers
        b = b + CONTROL * ((h-6)/2)
    else:
        offset = 2 * (h-4)
        w, b, v, c = layers[offset:offset+4]
    return np.clip(x+v@np.maximum(w@x+b,0)+c,0,1)


class Single(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.tmp = Path(scratch.name)
        cls.weights = unpack(BASE, NETWORK)
        cls.boards = CASES + [b.mirror() for b in CASES]
        assert {horizon(b) for b in cls.boards} == {4, 6, 8}

    def check(self, model, count):
        self.assertEqual(model.read_bytes(),BASE.read_bytes())
        pred = unpack(str(model)+".pred",PREDICTOR * count)
        traces = {}
        for mode in ("foresight", "fixedsix"):
            traces[mode] = []
            for board,move,r,trace in run(model,mode,self.boards,"go nodes 1600",EXE):
                h = horizon(board) if mode=="foresight" else 6
                self.assertEqual((r["mode"],r["horizon"],r["predictions"]),
                                 (mode,h,board.legal_moves.count()))
                x = embed(board,self.weights,board.turn)
                guess = predict(x,pred,h)
                np.testing.assert_allclose(r["forecast"],readout(guess,self.weights,board.turn), atol=.051)
                child = board.copy()
                child.push(move)
                z = embed(child,self.weights,child.turn)
                future = predict(z,pred,h)
                value = lambda a: round(100*(self.weights[2][0]@a+self.weights[3][0]))
                delta = (1 if board.turn else -1)*(value(z)-value(future))
                self.assertEqual(r["forecastDeltaCp"],delta)
                self.assertLessEqual(abs(r["forecastBiasCp"]),16)
                if r["forecastBiasCp"]:
                    self.assertEqual(r["forecastBiasCp"],np.clip(int(delta/12),-16,16))
                traces[mode].append((move,trace))
        for i,b in enumerate(self.boards):
            if horizon(b)==6:
                self.assertEqual(traces["foresight"][i],traces["fixedsix"][i])
        return traces

    def test_synthetic(self):
        rng = np.random.default_rng(712)
        single = self.tmp/"single.nnue"
        multi = self.tmp/"multi.nnue"
        for model in (single,multi):
            model.write_bytes(BASE.read_bytes())
        save(str(single)+".pred",[rng.normal(0,.04,shape) for shape in PREDICTOR])
        save(str(multi)+".pred",[rng.normal(0,.04,shape) for shape in PREDICTOR*3])
        self.check(single,1)
        self.check(multi,3)
        Path(str(single)+".pred").write_bytes(b"wrong size")
        self.assertIn("ERROR Expected a shared or three-head",uci([f"setoption name Model value {single}"],EXE))

    def test_off(self):
        def trace(exe):
            for _,m,r,t in run(BASE,"tuned",self.boards,"go nodes 1600",exe):
                self.assertEqual(r["predictions"],0)
                yield m,t,r
        self.assertEqual(list(trace(EXE)),list(trace(OFF)))
        log=uci([f"setoption name Model value {BASE}","setoption name Mode value foresight",
                 "position startpos","go nodes 1600","ucinewgame"],EXE)
        self.assertIn("ERROR Predictor not loaded",log)

    def test_shared(self):
        model = MODELS / "single/named712.nnue"
        if not Path(str(model)+".pred").exists():
            self.skipTest("Awaiting single predictor export")
        self.check(model,1)

    def test_separate(self):
        model = MODELS / "single/three712.nnue"
        if not Path(str(model)+".pred").exists():
            self.skipTest("Awaiting three-head export")
        self.check(model,3)

    def test_prior_calibration(self):
        # Reproduce the frozen rule's mean on the earlier calibration sample.
        # The PGN contains a timing comment only after an engine search.
        path = HERE.parent/"runs/horizon/games.pgn"
        if not path.exists():
            self.skipTest("Earlier calibration PGN unavailable")
        counts = Counter()
        for block in re.split(r'(?m)(?=^\[Event ")',path.read_text(encoding="utf8")):
            if not block.startswith(('[Event "OpenBench 448"]','[Event "OpenBench 459"]')):
                continue
            if int(re.search(r'\[Round "(\d+)"\]',block)[1]) % 4 != 1:
                continue
            game = chess.pgn.read_game(io.StringIO(block))
            b = game.board()
            for node in game.mainline():
                if getattr(node, "comments", None) or getattr(node, "comment", None):
                    counts[horizon(b)] += 1
                b.push(node.move)
        self.assertEqual(counts,{4:3054,6:3590,8:6709})


if __name__ == "__main__":
    unittest.main()
