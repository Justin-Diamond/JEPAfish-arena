"""Cross-check the native UCI evaluator against independent NumPy formulas.

Run .venv/Scripts/python.exe engine/test_engine.py after building the engine.
The separate JEPA-first binary and its readouts are covered by test_first.py.
"""
import json
import os
import random
import subprocess
import tempfile
from pathlib import Path
import unittest

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import chess
import numpy as np

HERE = Path(__file__).resolve().parent
ENGINE = HERE / os.environ.get("JEPA_TEST_ENGINE","jepa.exe")
RESEARCH_MODELS = sorted(p for p in (HERE.parent / "models").glob("*.nnue")
                         if p.name.lower() != "jepa-first.nnue")
HORIZONS = {
    "flex.nnue": (2, 4, 8),
    "flex6.nnue": (4, 6, 8),
    "large-fish.nnue": (4, 6, 8),
    "fixed6.nnue": (6,),
    "JEPAfish-v1.nnue": (4, 6, 8),
}
MODES = "plain heuristic searchless ordering adaptive surprise full latent tuned guided foresight".split()
STRUCTURAL_ADDITIVE = ("structural.nnue", "structural-only.nnue")
STRUCTURAL = (*STRUCTURAL_ADDITIVE, "structural-jepa.nnue")
PREDICTOR = [(64,512),(64,),(512,64),(512,)]
CASES = [
    chess.STARTING_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
    "4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 2",
    "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1",
    "4k3/8/8/8/8/8/p7/1R2K3 b - - 0 1",
    "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2",
]


def embed(board, weights, view):
    features, bias, _, _ = weights
    indices = [
        ((piece.piece_type-1) + (0 if piece.color == view else 6))*64 + (s if view else s^56)
        for s, piece in board.piece_map().items()
    ]
    own = np.clip(features[indices].sum(axis=0) + bias, 0, 1)
    mirror = [((idx+384)%768)^56 for idx in indices]
    opp = np.clip(features[mirror].sum(axis=0) + bias, 0, 1)
    return np.concatenate([own,opp])


def score(x, weights):
    return weights[2] @ x + weights[3]


def contributions(x, weights, factors):
    raw=score(x,weights)
    pairs=raw[1:].reshape(4,2)
    return 100*np.r_[(pairs[:,0]-pairs[:,1])*factors,raw[0]]


def value_cp(x,weights,factors):
    return np.clip(contributions(x,weights,factors).sum(),-20000,20000)


def readout(x, weights, turn):
    raw = score(x, weights)[1:].reshape(4,2)
    pairs = raw if turn else np.flip(raw, axis=-1)
    return np.clip(pairs * np.array([40,100,100,100])[:,None],0,100)


def forecast(x, predictor):
    w, b, v, c = predictor
    return np.clip(x + v @ np.maximum(w @ x+b, 0) + c, 0, 1)


def flex_horizon(b,horizons):
    if len(horizons)==1:
        return horizons[0]
    captures=len(list(b.generate_legal_captures()))
    if b.is_check() or any(m.promotion for m in b.legal_moves) or captures>=4:
        return horizons[0]
    return horizons[1] if captures else horizons[2]


def unpack(model, sizes):
    data = np.fromfile(model, dtype="<f4").astype(np.float64)
    assert len(data)==sum(np.prod(shape) for shape in sizes)
    result=[]
    for shape in sizes:
        n=np.prod(shape)
        result.append(data[:n].reshape(shape))
        data=data[n:]
    return result


class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.model = Path(cls.tmp.name) / "probe model.nnue"
        rng=np.random.default_rng(2026)
        raw=rng.normal(0, .09, 201481).astype("<f4")
        raw[196608:196864] += .22
        raw[196864:201472] *= .33
        raw[-8:]=.5
        raw.tofile(cls.model)
        rng.normal(0,.04,66112).astype("<f4").tofile(str(cls.model)+".pred")
        cls.special=[]
        for name,horizons in HORIZONS.items():
            model=Path(cls.tmp.name)/name
            raw.tofile(model)
            rng.normal(0,.04,len(horizons)*66112).astype("<f4").tofile(str(model)+".pred")
            cls.special.append(model)
        cls.additive=Path(cls.tmp.name)/"residual.nnue"
        # Include an out-of-bounds concept to test raw vs display-clipped inputs.
        raw[-8]=1.17
        raw[-7]=-.15
        raw.tofile(cls.additive)
        np.array([4.1, .75, -1.1, .8],dtype="<f4").tofile(str(cls.additive)+".add")
        cls.structural=[Path(cls.tmp.name)/name for name in STRUCTURAL]
        for model in cls.structural:
            head=raw.copy()
            if model.name=="structural-only.nnue":
                head[196864:196864+512]=0
                head[-9]=0
            head.tofile(model)
            if model.name in STRUCTURAL_ADDITIVE:
                Path(str(model)+".add").write_bytes(Path(str(cls.additive)+".add").read_bytes())
            Path(str(model)+".pred").write_bytes(Path(str(cls.model)+".pred").read_bytes())
        cls.process = subprocess.Popen([str(ENGINE)], text=True,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    @classmethod
    def tearDownClass(cls):
        cls.process.communicate("quit\n",timeout=10)
        cls.tmp.cleanup()
        if cls.process.returncode:
            raise AssertionError("Engine exited abnormally")

    def command(self, command, prefix="readyok"):
        self.process.stdin.write(command+"\n")
        self.process.stdin.flush()
        result=[]
        while True:
            line=self.process.stdout.readline()
            if not line or "ERROR" in line:
                self.fail((command, line))
            result.append(line.rstrip())
            if line.startswith(prefix):
                return result

    def configure(self, model, mode):
        self.command(f"setoption name Model value {model}\nsetoption name Mode value {mode}\nucinewgame\nisready")
        self.active_model=model

    def play(self, b, budget=5000):
        lines=self.command(f"position fen {b.fen()}\ngo nodes {budget}", "bestmove")
        move=b.parse_uci(lines[-1].split()[-1])
        data=json.loads(lines[-2].removeprefix("info string jepa "))
        if self.active_model.name.lower() in STRUCTURAL:
            self.assertEqual(data["conceptSet"],"structural")
        else:
            self.assertNotIn("conceptSet",data)
        info=lines[-3].split()
        self.assertIn(move, b.legal_moves)
        self.assertLessEqual(int(info[info.index("nodes")+1]),budget)
        self.assertEqual(lines[-2].count("jepa "),1)
        copy=b.copy()
        for pv in info[info.index("pv")+1:]:
            copy.push_uci(pv)
        return move,data,info

    def test_perft(self):
        self.assertEqual(self.command("position startpos\nperft 4","perft")[-1],"perft 197281")
        self.assertEqual(self.command(f"position fen {CASES[1]}\nperft 3","perft")[-1],"perft 97862")

    def project(self,candidate=""):
        lines=self.command(f"project {candidate}\nisready")
        self.assertEqual(len(lines),2)
        self.assertTrue(lines[0].startswith("projection "))
        return json.loads(lines[0].removeprefix("projection "))

    def test_projection(self):
        self.configure(self.additive,"plain")
        self.command("position startpos\nisready")
        self.assertIsNone(self.project())  # No predictor.
        self.assertIsNone(self.project("e2e4"))
        self.configure(self.model,"plain")
        self.command("position startpos moves f2f3 e7e5 g2g4 d8h4\nisready")
        self.assertIsNone(self.project())  # Mate.
        weights=unpack(self.model,[(768,256),(256,),(9,512),(9,)])
        pred=unpack(str(self.model)+".pred",[(64,512),(64,),(512,64),(512,)])
        for fen in CASES:
            with self.subTest(fen=fen):
                b=chess.Board(fen)
                self.command(f"position fen {fen}\nisready")
                before=self.command("eval","eval")
                p=self.project()
                self.assertNotIn("candidate",p)
                self.assertEqual(before,self.command("eval","eval"))
                _,data,_=self.play(b,1000)
                self.assertEqual(p,self.project())
                self.assertEqual(p["forecast"],data["forecast"])
                self.assertEqual(p["horizon"],4)
                self.assertEqual(len(p["moves"]),4)
                self.assertGreater(p["candidates"],b.legal_moves.count())
                view=b.turn
                x=embed(b,weights,view)
                target=forecast(x,pred)
                for uci in p["moves"]:
                    self.assertFalse(b.is_game_over())
                    b.push_uci(uci)
                self.assertAlmostEqual(p["mse"],np.mean((embed(b,weights,view)-target)**2),delta=1e-7)
                self.assertAlmostEqual(p["copyMse"],np.mean((x-target)**2),delta=1e-7)

    def test_candidate_projection(self):
        self.configure(self.model,"foresight")
        self.command("position startpos moves f2f3 e7e5 g2g4\nisready")
        for invalid in ("d8h4","bad","e2e4","b8c6 e2e4"):
            self.assertIsNone(self.project(invalid))
        arena=HERE.parent/"models"/"arena.nnue"
        for model in [self.model]+([arena] if Path(str(arena)+".pred").exists() else []):
            weights=unpack(model,[(768,256),(256,),(9,512),(9,)])
            pred=unpack(str(model)+".pred",[(64,512),(64,),(512,64),(512,)])
            self.configure(model,"foresight")
            for moves in ("","e2e4"):
                with self.subTest(model=model.name,moves=moves):
                    b=chess.Board()
                    if moves:
                        b.push_uci(moves)
                    chosen,data,_=self.play(b,5000)
                    p=self.project(chosen.uci())
                    self.assertEqual(p["candidate"],chosen.uci())
                    self.assertEqual(p["horizon"],4)
                    self.assertEqual(len(p["moves"]),4)
                    sign=1 if b.turn else -1
                    self.assertEqual(sign*p["deltaCp"],data["forecastDeltaCp"])
                    b.push(chosen)
                    view=b.turn
                    x=embed(b,weights,view)
                    target=forecast(x,pred)
                    self.assertAlmostEqual(p["expectedCp"],-100*score(target,weights)[0],delta=.501)
                    self.assertAlmostEqual(p["deltaCp"]-p["expectedCp"],100*score(x,weights)[0],delta=.501)
                    np.testing.assert_allclose(p["forecast"],readout(target,weights,view),atol=.051)
                    self.assertAlmostEqual(p["copyMse"],np.mean((x-target)**2),delta=1e-7)
                    for uci in p["moves"]:
                        b.push_uci(uci)
                    self.assertAlmostEqual(p["mse"],np.mean((embed(b,weights,view)-target)**2),delta=1e-7)

    def test_network_parity(self):
        for model in [self.model,self.additive,*self.special,*self.structural,*RESEARCH_MODELS]:
            with self.subTest(model=model.name):
                weights=unpack(model,[(768,256),(256,),(9,512),(9,)])
                add=Path(str(model)+".add")
                factors=unpack(add,[(4,)])[0] if model.name.lower()!="structural-jepa.nnue" and add.exists() else np.zeros(4)
                sidecar=Path(str(model)+".pred")
                if sidecar.exists():
                    horizons=HORIZONS.get(model.name,(4,))
                    heads=unpack(sidecar,PREDICTOR*len(horizons))
                    predictors={h:heads[i*4:i*4+4] for i,h in enumerate(horizons)}
                self.configure(model,"searchless")
                for fen in CASES:
                    b=chess.Board(fen)
                    z=embed(b,weights,b.turn)
                    _,data,info=self.play(b)
                    self.assertEqual(int(info[info.index("nodes")+1]),b.legal_moves.count())
                    output=self.command("eval","eval")[-1]
                    self.assertAlmostEqual(float(output.split()[-1]),value_cp(z,weights,factors),delta=.501)
                    np.testing.assert_allclose(data["current"],readout(z,weights,b.turn),atol=.051)
                    if sidecar.exists():
                        horizon=flex_horizon(b,horizons)
                        pred=predictors[horizon]
                        np.testing.assert_allclose(data["forecast"],readout(forecast(z,pred),weights,b.turn),atol=.051)
                        self.assertEqual(data["horizon"],horizon)
                    else:
                        self.assertNotIn("forecast",data)
                    # Child scores use incremental updates, with mate and draw overrides.
                    scores=[]
                    for move in list(b.legal_moves):
                        b.push(move)
                        child=embed(b,weights,b.turn)
                        scores.append(0 if b.is_game_over() else -value_cp(child,weights,factors))
                        b.pop()
                    self.assertAlmostEqual(float(info[info.index("cp")+1]),max(scores),delta=.501)

    def test_adaptive_horizons(self):
        for synthetic in self.special:
            model=HERE.parent/"models"/synthetic.name
            with self.subTest(name=synthetic.name):
                self.check_horizons(model if model.exists() else synthetic)

    def check_horizons(self,model):
        cases=[
            (chess.STARTING_FEN,8),
            ("4k3/8/8/8/8/8/8/4R1K1 b - - 0 1",2),  # Check, zero captures.
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1",2),   # Promotion, zero captures.
            (CASES[4],4),  # One legal en passant capture.
            ("rn1qkbnr/ppp1pp1p/8/3p2p1/1P1P2b1/2N4N/P1P1PPPP/R1BQKB1R w KQkq - 0 5",4),
            ("rn1qkbnr/ppp1pp1p/8/3p2p1/1P1P4/2N1Pb1N/P1P2PPP/R1BQKB1R w KQkq - 1 6",2),
        ]
        horizons=HORIZONS[model.name]
        fixed=Path(self.tmp.name)/"fixed.nnue"
        fixed.write_bytes(model.read_bytes())
        heads=Path(str(model)+".pred").read_bytes()
        size=66112*4
        for fen,original in cases:
            b=chess.Board(fen)
            h=horizons[(2,4,8).index(original)] if len(horizons)>1 else horizons[0]
            self.assertEqual(flex_horizon(b,horizons),h)
            start=horizons.index(h)*size
            Path(str(fixed)+".pred").write_bytes(heads[start:start+size])
            for mode in ("guided","foresight"):
                with self.subTest(mode=mode,fen=fen):
                    self.configure(model,mode)
                    move,data,info=self.play(b,3000)
                    self.assertEqual(data["horizon"],h)
                    root=self.project()
                    self.assertEqual(root["forecast"],data["forecast"])
                    child=self.project(move.uci())
                    for p in (root,child):
                        self.assertEqual(p["horizon"],h)
                        self.assertEqual(len(p["moves"]),h)
                        board=b.copy()
                        if "candidate" in p:
                            board.push_uci(p["candidate"])
                        for uci in p["moves"]:
                            board.push_uci(uci)
                    self.configure(fixed,mode)
                    other,control,trace=self.play(b,3000)
                    self.assertEqual(move,other)
                    self.assertEqual(info[:info.index("nps")],trace[:trace.index("nps")])
                    self.assertEqual(info[info.index("pv"):],trace[trace.index("pv"):])
                    self.assertEqual(control["horizon"],4)
                    self.assertEqual(data,{**control,"horizon":h})
                    direct=self.project(other.uci())
                    for key in ("expectedCp","deltaCp","forecast","copyMse"):
                        self.assertEqual(child[key],direct[key])

    def test_predictor_sizes(self):
        for synthetic in self.special:
            with self.subTest(name=synthetic.name):
                self.check_predictor_size(synthetic)

    def check_predictor_size(self,synthetic):
        with tempfile.TemporaryDirectory() as folder:
            model=Path(folder)/synthetic.name
            model.write_bytes(synthetic.read_bytes())
            count=len(HORIZONS[synthetic.name])
            required=66112*4*count
            for size in (None,66112*4*2,required-1,required+1):
                if size is not None:
                    Path(str(model)+".pred").write_bytes(bytes(size))
                commands=f"setoption name Model value {model}\nproject\nquit\n"
                result=subprocess.run([str(ENGINE)],text=True,input=commands,
                                      capture_output=True,check=True,timeout=10)
                self.assertIn("ERROR Missing or invalid",result.stdout)
                self.assertIn("projection null",result.stdout)

    def test_additive_breakdown(self):
        for model in [*self.structural,self.additive,*RESEARCH_MODELS]:
            add=Path(str(model)+".add")
            if model.name.lower()=="structural-jepa.nnue" or not add.exists():
                continue
            weights=unpack(model,[(768,256),(256,),(9,512),(9,)])
            factors=unpack(add,[(4,)])[0]
            self.configure(model,"plain")
            for fen in CASES:
                with self.subTest(model=model.name,fen=fen):
                    b=chess.Board(fen)
                    _,data,_=self.play(b,1000)
                    terms=data["breakdown"]
                    if model.name.lower()=="structural-only.nnue":
                        self.assertEqual(terms[4],0)
                    self.assertTrue(all(type(v) is int for v in terms))
                    self.assertEqual(sum(terms),data["staticCp"])
                    sign=1 if b.turn else -1
                    actual=int(self.command("eval","eval")[-1].split()[-1])
                    self.assertEqual(data["staticCp"],sign*actual)
                    cp=contributions(embed(b,weights,b.turn),weights,factors)
                    np.testing.assert_allclose(terms,sign*cp,atol=1.001)
        # Switching back to a conventional model must reset both weights and telemetry.
        self.configure(self.model,"plain")
        _,data,_=self.play(chess.Board(),1000)
        self.assertNotIn("breakdown",data)
        self.assertNotIn("staticCp",data)

    def test_tuned_blend(self):
        self.configure(self.model,"plain")
        neural={}
        for fen in CASES:
            self.command(f"position fen {fen}\nisready")
            neural[fen]=int(self.command("eval","eval")[-1].split()[-1])
        for mode in ("tuned","guided","foresight"):
            self.configure(self.model,mode)
            for fen in CASES:
                with self.subTest(mode=mode,fen=fen):
                    b=chess.Board(fen)
                    _,data,_=self.play(b,1000)
                    sign=1 if b.turn else -1
                    nn,heuristic,combined=data["blendCp"]
                    self.assertTrue(all(type(cp) is int for cp in data["blendCp"]))
                    self.assertEqual(nn,sign*neural[fen])
                    self.assertEqual(combined,int((nn+heuristic)/2))
                    actual=int(self.command("eval","eval")[-1].split()[-1])
                    self.assertEqual(combined,sign*actual)
                    self.assertNotIn("staticCp",data)

    def test_malformed_sidecar(self):
        for name in ("residual.nnue","concepts.nnue",*STRUCTURAL_ADDITIVE):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                self.check_malformed_sidecar(Path(folder)/name)

    def check_malformed_sidecar(self,model):
        model.write_bytes(self.additive.read_bytes())
        for raw in [None,b"",b"x"*17,np.full(4,np.nan,dtype="<f4").tobytes()]:
            if raw is not None:
                Path(str(model)+".add").write_bytes(raw)
            commands=(f"setoption name Model value {self.model}\n"
                      f"setoption name Model value {model}\neval\nquit\n")
            result=subprocess.run([str(ENGINE)],text=True,input=commands,
                                  capture_output=True,check=True,timeout=10)
            self.assertIn("ERROR Missing or invalid additive weights",result.stdout)
            self.assertNotIn("eval ",result.stdout)

    def test_latent_cosine(self):
        weights=unpack(self.model,[(768,256),(256,),(9,512),(9,)])
        pred=unpack(str(self.model)+".pred",[(64,512),(64,),(512,64),(512,)])
        self.configure(self.model,"latent")
        for fen in CASES:
            b=chess.Board(fen)
            chosen,_,info=self.play(b)
            self.assertNotIn("score",info)
            target=forecast(embed(b,weights,b.turn),pred)
            scores={}
            for move in list(b.legal_moves):
                b.push(move)
                child=embed(b,weights,not b.turn)
                scores[move]=0 if b.is_game_over() else np.dot(child,target)/np.linalg.norm(child)
                b.pop()
            self.assertAlmostEqual(scores[chosen],max(scores.values()),delta=1e-5)

    def test_decision_isolation(self):
        # Identical model with the predictor removed should give identical search.
        plain = Path(self.tmp.name) / "plain.nnue"
        plain.write_bytes(self.model.read_bytes())
        # Destroy all the linear probes while preserving the latent policy.
        latent = Path(self.tmp.name) / "latent.nnue"
        raw = np.fromfile(self.model, dtype="<f4")
        raw[196864:] = 0
        raw.tofile(latent)
        Path(str(latent)+".pred").write_bytes(Path(str(self.model)+".pred").read_bytes())
        for mode, altered in [("plain",plain),("latent",latent)]:
            with self.subTest(mode=mode):
                def sequence(path):
                    self.configure(path,mode)
                    traces=[]
                    for fen in CASES:
                        move,_,info=self.play(chess.Board(fen))
                        traces.append((move,info[:info.index("nps")],info[info.index("pv"):]))
                    return traces
                self.assertEqual(sequence(self.model),sequence(altered))

    def test_modes(self):
        rng=random.Random(17)
        for mode in MODES:
            with self.subTest(mode=mode):
                self.configure(self.model,mode)
                b=chess.Board()
                for san in ["f3","e5","g4"]:
                    b.push_san(san)
                move,_,info=self.play(b)
                self.assertEqual(move.uci(),"d8h4")
                self.assertIn("mate",info)
                b=chess.Board()
                for _ in range(12):
                    move,data,_=self.play(b,2000)
                    self.assertEqual(data["mode"],mode)
                    if mode in {"adaptive","ordering","surprise","full","guided","foresight"}:
                        self.assertEqual(data["predictions"],b.legal_moves.count())
                    if mode=="plain":
                        self.assertEqual(data["predictions"],0)
                    b.push(move)
                    if b.is_game_over():
                        break
                    b.push(rng.choice(list(b.legal_moves)))
                    if b.is_game_over():
                        break

    def test_frontier_scoring(self):
        model=HERE.parent/"models/flex6.nnue"
        weights=unpack(model,[(768,256),(256,),(9,512),(9,)])
        heads=unpack(str(model)+".pred",PREDICTOR*3)
        horizons=HORIZONS[model.name]
        for mode in ("leaf","rootleaf","jepaonly","both"):
            self.configure(model,mode)
            direct=mode in ("jepaonly","both")
            root=mode in ("both","rootleaf")
            for fen in CASES:
                b=chess.Board(fen)
                if fen==CASES[-1]:
                    b.push_san("g4")
                h=flex_horizon(b,horizons)
                j=horizons.index(h)*4
                z=embed(b,weights,b.turn)
                future=round(100*score(forecast(z,heads[j:j+4]),weights)[0])
                with self.subTest(mode=mode,fen=fen):
                    lines=self.command(f"position fen {b.fen()}\neval","eval")
                    got=int(lines[-1].split()[1])
                    move,d,info=self.play(b,2000)
                    self.assertEqual(d["horizon"],h)
                    self.assertEqual(d["evalCp"],got)
                    self.assertEqual(d["rootForecasts"],b.legal_moves.count() if root else 0)
                    self.assertEqual(d["predictions"],sum(d[k] for k in
                        ("rootForecasts","leafForecasts","internalForecasts")))
                    self.assertGreater(d["leafForecasts"],0)
                    self.assertEqual("forecastBiasCp" in d,root)
                    if direct:
                        self.assertAlmostEqual(got,future,delta=1)
                    else:
                        self.assertEqual(d["internalForecasts"],0)
                        self.configure(model,"tuned")
                        base=int(self.command("eval","eval")[-1].split()[1])
                        self.configure(model,mode)
                        now=round(100*score(z,weights)[0])
                        self.assertAlmostEqual(got,base+max(-16,min(16,int((future-now)/12))),delta=1)
                    if fen==CASES[-1]:
                        self.assertEqual(move.uci(),"d8h4")
                        self.assertIn("mate",info)
                        self.assertEqual(d.get("forecastBiasCp",0),0)

    def test_structural_telemetry(self):
        for mode in MODES:
            for model in [*self.structural,self.model]:
                with self.subTest(model=model.name,mode=mode):
                    self.configure(model,mode)
                    _,data,_=self.play(chess.Board(),1000)
                    expected=mode=="plain" and model.name in STRUCTURAL_ADDITIVE
                    self.assertEqual("breakdown" in data,expected)
                    self.assertEqual("staticCp" in data,expected)
                    self.assertEqual("blendCp" in data,mode in ("tuned","guided","foresight"))

if __name__=="__main__":
    unittest.main(verbosity=2)


