"""Verify both live 384 packages against independent inference and cold tuned search."""
import unittest

from test_engine import HERE, embed, np, readout, score, unpack
from test_policy import run
from test_single import CASES, horizon, predict

ROOT=HERE.parent
EXE=HERE/"jepa-order384.exe"
BASE=ROOT/"models/named/dozen384.nnue"
OUT=ROOT/"models/presearch384"
BOARDS=CASES+[b.mirror() for b in CASES]
NETWORK=[(768,192),(192,),(9,384),(9,)]
PRED=[(64,384),(64,),(384,64),(384,)]


class Order384(unittest.TestCase):
    def test_parity(self):
        self.assertEqual({horizon(b) for b in BOARDS},{4,6,8})
        weights=unpack(BASE,NETWORK)
        control=list(run(BASE,"tuned",BOARDS,"go nodes 4000",HERE/"jepa-384.exe"))
        for stem,count in (("shared384",1),("three384",3)):
            net=OUT/(stem+".nnue")
            self.assertEqual(net.read_bytes(),BASE.read_bytes())
            heads=unpack(str(net)+".pred",PRED*count)
            traces={}
            for mode in ("tuned","ordering","order6","foresight"):
                traces[mode]=[]
                for i,(b,move,r,trace) in enumerate(run(net,mode,BOARDS,"go nodes 4000",EXE)):
                    self.assertIn(move,b.legal_moves)
                    h=6 if mode=="order6" else horizon(b)
                    calls=sum(not b.is_capture(m) and not m.promotion for m in b.legal_moves)
                    if mode=="foresight": calls=b.legal_moves.count()
                    if mode=="tuned": calls=0
                    self.assertEqual((r["mode"],r["horizon"],r["predictions"]),(mode,h,calls))
                    x=embed(b,weights,b.turn)
                    np.testing.assert_allclose(r["current"],readout(x,weights,b.turn),atol=.051)
                    np.testing.assert_allclose(r["forecast"],readout(predict(x,heads,h),weights,b.turn),atol=.051)
                    self.assertEqual(r["blendCp"],control[i][2]["blendCp"])
                    self.assertEqual("forecastBiasCp" in r,mode=="foresight")
                    if mode=="foresight":
                        child=b.copy()
                        child.push(move)
                        y=embed(child,weights,child.turn)
                        cp=lambda v:round(100*float(score(v,weights)[0]))
                        delta=(1 if b.turn else -1)*(cp(y)-cp(predict(y,heads,h)))
                        self.assertEqual(r["forecastDeltaCp"],delta)
                        if r["forecastBiasCp"]:
                            self.assertEqual(r["forecastBiasCp"],np.clip(int(delta/12),-16,16))
                    traces[mode].append((move,trace))
            self.assertEqual(traces["tuned"],[(m,t) for _,m,_,t in control])
            self.assertNotEqual(traces["tuned"],traces["ordering"])
            for i,b in enumerate(BOARDS):
                if horizon(b)==6:
                    self.assertEqual(traces["ordering"][i],traces["order6"][i])


if __name__=="__main__":
    unittest.main()
