"""Check -Width520 and -Drift against independent NumPy inference."""
from pathlib import Path
import random
import tempfile
import unittest

from test_engine import HERE, chess, embed, np, readout, score, unpack
from test_first import uci
from test_policy import run
from test_scale import save
from test_single import CASES, EXE as ORIGINAL, NETWORK, PREDICTOR, predict

MODELS=HERE.parent/"models"
SINGLE=MODELS/"single/named712.nnue"
THREE=MODELS/"single/three712.nnue"
NAMED=MODELS/"named/named520.nnue"
DRIFT=HERE/"jepa-drift.exe"
WIDTH520=HERE/"jepa-520.exe"
SHAPES=[(768,260),(260,),(9,520),(9,)]


def boards():
    examples=CASES+[b.mirror() for b in CASES]
    b=chess.Board()
    rand=random.Random(520)
    for i in range(150):
        if b.is_game_over(): b.reset()
        if i%3==0: examples.append(b.copy(stack=False))
        b.push(rand.choice(list(b.legal_moves)))
    return examples


class TestControls(unittest.TestCase):
    def test_width520(self):
        weights=unpack(NAMED,SHAPES)
        cases=boards()
        expected=[]
        for b,m,r,t in run(NAMED,"tuned",cases,"go nodes 1200",WIDTH520):
            self.assertEqual(r["predictions"],0)
            self.assertNotIn("forecast",r)
            z=embed(b,weights,b.turn)
            cp=(1 if b.turn else -1)*100*score(z,weights)[0]
            self.assertAlmostEqual(r["blendCp"][0],cp,delta=.501)
            np.testing.assert_allclose(r["current"],readout(z,weights,b.turn),atol=.051)
            expected.append((m,t,r))
        # Padding by 96 per side preserves SIMD lanes, including the boundary.
        with tempfile.TemporaryDirectory() as tmp:
            probe=Path(tmp)/"padded.nnue"
            f,b,h,o=weights
            save(probe,[np.pad(f,((0,0),(0,96))),np.pad(b,(0,96)),
                        np.pad(h.reshape(9,2,260),((0,0),(0,0),(0,96))),o])
            rows=run(probe,"tuned",cases,"go nodes 1200",HERE/"jepa-712.exe")
            self.assertEqual(expected,[(m,t,r) for _,m,r,t in rows])

    def test_previous_modes(self):
        for model in (SINGLE,THREE):
            for mode in ("foresight","tuned","fixedsix"):
                def trace(exe):
                    return [(m,t,r) for _,m,r,t in run(model,mode,CASES,"go nodes 1200",exe)]
                self.assertEqual(trace(ORIGINAL),trace(DRIFT))
        log=uci([f"setoption name Model value {THREE}","setoption name Mode value drift",
                 "position startpos","go nodes 1000","ucinewgame"],DRIFT)
        self.assertIn("ERROR Drift requires the shared predictor",log)

    def test_drift(self):
        weights=unpack(SINGLE,NETWORK)
        layers=unpack(str(SINGLE)+".pred",PREDICTOR)
        selected=set()
        for b,m,r,_ in run(SINGLE,"drift",boards(),"go nodes 1200",DRIFT):
            x=embed(b,weights,b.turn)
            mse=np.mean((predict(x,layers,6)-x)**2)
            self.assertAlmostEqual(r["driftMse"],mse,delta=1e-7)
            h=8 if mse<=.0009580397494134589 else 4 if mse>=.002437420366288793 else 6
            selected.add(h)
            self.assertEqual((r["mode"],r["horizon"],r["calibrationForecasts"]),("drift",h,1))
            self.assertEqual(r["predictions"],b.legal_moves.count())
            pred=predict(x,layers,h)
            np.testing.assert_allclose(r["forecast"],readout(pred,weights,b.turn),atol=.051)
            child=b.copy()
            child.push(m)
            z=embed(child,weights,child.turn)
            v=lambda a: round(100*score(a,weights)[0])
            delta=(1 if b.turn else -1)*(v(z)-v(predict(z,layers,h)))
            self.assertEqual(r["forecastDeltaCp"],delta)
        self.assertEqual(selected,{4,6,8})


if __name__=="__main__":
    unittest.main()
