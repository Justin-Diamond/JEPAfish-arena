"""Check the two flagship web players against their exact OpenBench builds."""
from itertools import islice
import json
import chess.engine
from test_web384 import ROOT, call, positions, BUDGET, BENCHMARK
from super384 import EXE, NET, PRED

def check(route, mode, model):
    boards = list(islice(positions(), 48))
    requests = [dict(type="go",fen=b.fen(),nodes=BUDGET) for b in boards]
    results = call(requests, "engine/worker.js?model="+route)
    assert len(results)==len(boards)
    with chess.engine.SimpleEngine.popen_uci(str(EXE),cwd=str(EXE.parent),timeout=60) as exe:
        exe.configure({"Hash":16,"Mode":mode,"Model":str(model)})
        for board,web in zip(boards,results,strict=True):
            native=exe.play(board,chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
            report=json.loads(native.info["string"].removeprefix("jepa "))
            js=web["info"]
            assert js["mode"]==report["mode"]==mode
            assert js["predictions"]==report["predictions"]==int(mode=="super")
            for key in ("windowCp","attempts","retries","failLow","failHigh","blendCp","horizon"):
                assert js.get(key)==report.get(key),(key,js.get(key),report.get(key),board.fen())
            if mode=="super":
                assert abs(js["driftMse"]-report["driftMse"])<1e-7
            else:
                assert js["driftMse"] is None
            assert web["move"]==native.move.uci()
            assert js["pv"]==[m.uci() for m in native.info["pv"]]
            assert all(js[k]==native.info[k] for k in ("depth","nodes","seldepth"))
            v=native.info["score"].pov(board.turn)
            assert (js["mate"],js["score"])==(v.mate(),v.score())
    print(route,len(boards),"verified moves, search lines, windows and scores")

if __name__=="__main__":
    assert (ROOT/"public/engine/JEPAfish-live.pred").read_bytes()==PRED.read_bytes()
    check("jepafish","super",NET)
    check("benchmark","fixed",BENCHMARK)
