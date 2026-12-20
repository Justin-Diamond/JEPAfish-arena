"""Numerical, search and control checks for engine/build.ps1 -Presearch."""
from pathlib import Path
import tempfile
import unittest

from test_engine import HERE, chess, embed, np, readout, score, unpack
from test_policy import run
from test_scale import save
from test_single import CASES, horizon, predict

ENGINE = HERE / "jepa-presearch.exe"
MODELS = HERE.parent / "models/presearch"
NETWORK = [(768,260), (260,), (9,520), (9,)]
PREDICTOR = [(64,520), (64,), (520,64), (520,)]
BOARDS = CASES + [b.mirror() for b in CASES]


class Presearch(unittest.TestCase):
    def test_exported(self):
        for stem, count in (("shared520",1), ("three520",3)):
            model = MODELS / (stem + ".nnue")
            weights = unpack(model, NETWORK)
            heads = unpack(str(model)+".pred", PREDICTOR * count)
            traces = {}
            for mode in ("tuned", "ordering", "order6", "foresight"):
                traces[mode] = []
                for b, move, row, trace in run(model, mode, BOARDS, "go nodes 1600", ENGINE):
                    self.assertIn(move, b.legal_moves)
                    h = 6 if mode == "order6" else horizon(b)
                    n = sum(not b.is_capture(m) and not m.promotion for m in b.legal_moves)
                    if mode == "foresight":
                        n = b.legal_moves.count()
                    elif mode == "tuned":
                        n = 0
                    self.assertEqual((row["mode"],row["horizon"],row["predictions"]), (mode,h,n))
                    x = embed(b,weights,b.turn)
                    np.testing.assert_allclose(row["forecast"],readout(predict(x,heads,h),weights,b.turn),atol=.051)
                    self.assertEqual("forecastBiasCp" in row, mode=="foresight")
                    if mode == "foresight":
                        child = b.copy()
                        child.push(move)
                        x = embed(child,weights,child.turn)
                        cp = lambda z: round(100*float(score(z,weights)[0]))
                        delta = (1 if b.turn else -1)*(cp(x)-cp(predict(x,heads,h)))
                        self.assertEqual(row["forecastDeltaCp"],delta)
                        self.assertLessEqual(abs(row["forecastBiasCp"]),16)
                    traces[mode].append((move,trace))
            reference = [(m,t) for _,m,_,t in run(model,"tuned",BOARDS,"go nodes 1600",HERE/"jepa-520.exe")]
            self.assertEqual(traces["tuned"],reference)
            self.assertNotEqual(traces["tuned"],traces["ordering"])
            for i,b in enumerate(BOARDS):
                if horizon(b)==6:
                    self.assertEqual(traces["ordering"][i],traces["order6"][i])

    def test_tie_break(self):
        # The initial two knight moves tie in the rule evaluation. Encode just
        # one landing square, readable only via the future vector. Reversing
        # the predictor's preference must change the move but leave cp intact.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"toy.nnue"
            features, bias, head, offset = [np.zeros(s) for s in NETWORK]
            for k in range(8):
                head[k+1,256+k//2+260*(k%2)] = 1
            head[0,2] = -1
            features[64+chess.C3,0] = features[64+chess.F3,1] = 1
            save(path,[features,bias,head,offset])
            boards = [chess.Board(), chess.Board()]
            boards[1].turn = chess.BLACK
            for i,expected in enumerate((["b1c3","b8c6"], ["g1f3","g8f6"])):
                w,b,v,c = [np.zeros(s) for s in PREDICTOR]
                w[0,260+i] = v[2,0] = 1
                save(str(path)+".pred",[w,b,v,c])
                for mode in ("ordering","order6"):
                    for choice,(_,move,row,trace) in zip(expected,run(path,mode,boards,"go depth 1",ENGINE)):
                        self.assertEqual(move.uci(),choice)
                        self.assertIn("score cp 15 ",trace[-1])
                        self.assertNotIn("forecastBiasCp",row)


if __name__ == "__main__":
    unittest.main()
