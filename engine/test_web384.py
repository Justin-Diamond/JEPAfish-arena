"""Check historical and 384 routing and native parity. Add --benchmark for the released control."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import chess
import chess.engine
from test_engine import embed, np, readout, score, unpack
from test_web import HOST

ROOT=Path(__file__).resolve().parents[1]
NET=ROOT/"public/engine/JEPAfish-384.nnue"
MODEL=ROOT/"models/named/dozen384.nnue"
FINAL=ROOT/"models/dozen-million/dozen.nnue"
BENCHMARK=ROOT/"models/benchmark384-million/benchmark.nnue"
BENCH_NET=NET.with_name("Benchmark-384.nnue")
WORKER="engine/worker.js?model=384"
BENCH_WORKER="engine/worker.js?model=benchmark384"
PROBES=64
BUDGET=8000


def call(inputs,url=WORKER,root=ROOT):
    # Run the shipped worker with the existing Node harness. Log every file it requests.
    host=HOST.replace("globalThis.fetch = async location => new Response(readFileSync(location));",
        """const loaded=[];
globalThis.fetch = async location => {loaded.push(location.pathname.split('/').pop()); return new Response(readFileSync(location));};""")
    host=host.replace("JSON.stringify(responses)","JSON.stringify({responses,loaded})")
    inputs=[dict(request,id=i) for i,request in enumerate(inputs)]
    task=subprocess.run(["node","--input-type=module","-e",host,url],cwd=root,input=json.dumps(inputs),
                        capture_output=True,text=True,check=True,timeout=90)
    data=json.loads(task.stdout)
    ready,*rows=data["responses"]
    assert ready=={"type":"ready"},ready
    assert [r["id"] for r in rows]==list(range(len(inputs)))
    if url in (WORKER,BENCH_WORKER):
        file=BENCH_NET if url==BENCH_WORKER else NET
        assert sorted(data["loaded"])==[file.name,"JEPAfish-384.wasm"],data["loaded"]
    return rows


def benchmark_route():
    # The test uses an isolated public directory with a known 48k evaluator.
    # Missing or incorrect routing cannot fall back to the deployed JEPAfish.
    with tempfile.TemporaryDirectory(prefix="worker384-route-") as folder:
        root=Path(folder)
        engine=root/"public/engine"
        engine.mkdir(parents=True)
        for name in ("worker.js","JEPAfish-384.wasm"):
            shutil.copyfile(NET.parent/name,engine/name)
        shutil.copyfile(MODEL,engine/BENCH_NET.name)
        evaluation,explain,play=call([dict(type=t,nodes=BUDGET) for t in ("evaluate","explain","go")],
                                     BENCH_WORKER,root)
        assert [r["type"] for r in (evaluation,explain,play)]==["evaluation","explanation","bestmove"]
        assert explain["model"]=="benchmark384" and len(explain["pieces"])==32
        assert evaluation["info"]["blendCp"]==play["info"]["blendCp"]
        assert evaluation["info"]["current"]==play["info"]["current"]
        assert play["info"]["mode"]=="tuned" and play["info"]["predictions"]==0
        assert play["move"]==play["info"]["pv"][0]
        assert chess.Board().parse_uci(play["move"]) in chess.Board().legal_moves
    print("Verified benchmark384 routing in a temporary worker directory.")


def controls():
    probes=[dict(type="go",nodes=BUDGET),dict(type="explain")]
    go,explain=call(probes,"engine/worker.js")
    assert go["info"]["mode"]=="foresight" and go["info"]["predictions"]==20
    assert explain["withForecast"]["move"]==go["move"] and explain["withoutForecast"]["info"]["predictions"]==0
    go,explain=call(probes,"opponents/worker.js?engine=baseline")
    assert go["info"]["mode"]=="tuned" and go["info"]["predictions"]==0
    assert explain["type"]=="error"
    bad=[dict(moves=["e2e5"]),dict(fen="bad"),dict(moves=["e2e4"],fen=chess.STARTING_FEN)]
    ended=[dict(moves=["g1f3","g8f6","f3g1","f6g8"]*2),dict(moves=["f2f3","e7e5","g2g4","d8h4"]),
           dict(fen="4k3/8/8/8/8/8/8/4K3 w - - 0 1"),dict(fen="7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")]
    out=call([dict(type="go",nodes=400,**probe) for probe in bad+ended]+
             [dict(type="evaluate",**probe) for probe in ended]+
             [dict(type="go",ms=100,moves=["f2f3","e7e5","g2g4"])])
    assert all(r["type"]=="error" for r in out[:len(bad)+len(ended)])
    assert all(r["info"]["terminal"] for r in out[len(bad)+len(ended):-1])
    assert out[-1]["move"]=="d8h4" and out[-1]["info"]["mate"]==1


def positions():
    for line in (ROOT/"bench/target400.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"): continue
        b=chess.Board()
        for san in line.split("|")[1].split(): b.push_san(san)
        yield b


def parity(benchmark=False):
    net,url=(BENCH_NET,BENCH_WORKER) if benchmark else (NET,WORKER)
    assert net.stat().st_size==604452
    weights_bytes=net.read_bytes()
    candidates=[BENCHMARK] if benchmark else [MODEL,FINAL]
    model=next((p for p in candidates if p.is_file() and weights_bytes==p.read_bytes()),None)
    assert model is not None, f"{net} does not match a supported training export"
    manifest=json.loads(model.with_suffix(".json").read_bytes())
    assert manifest["sha256"]==hashlib.sha256(weights_bytes).hexdigest()
    assert manifest["training_games"]==(48000 if model==MODEL else 1000000)
    assert manifest["explicit_per_side"]==12 and manifest["trainable_evaluator_parameters"]==148033
    if benchmark:
        assert manifest["mode"]=="baseline" and manifest["concept_supervision"] is True
    weights=unpack(net,[(768,192),(192,),(9,384),(9,)])
    boards=list(positions())[:PROBES]
    assert len(boards)==PROBES and {b.turn for b in boards}=={True,False}
    requests=[dict(type=t,fen=b.fen(),moves=[m.uci() for m in b.move_stack],nodes=BUDGET)
              for b in boards for t in ("evaluate","explain","go")]
    reports=call(requests,url)
    exe=chess.engine.SimpleEngine.popen_uci(str(ROOT/"engine/jepa-384.exe"))
    pieces=0
    try:
        exe.configure({"Mode":"tuned","Model":str(model),"Hash":16})
        for i,b in enumerate(boards):
            static,occlusion,play=reports[3*i:3*i+3]
            assert [r["type"] for r in (static,occlusion,play)]==["evaluation","explanation","bestmove"]
            a=static["info"]
            js=play["info"]
            assert a["mode"]==js["mode"]=="tuned" and not a["terminal"] and js["predictions"]==0
            assert not any("forecast" in k.lower() or k=="horizon" for d in (a,occlusion,js) for k in d)
            assert a["blendCp"]==js["blendCp"] and a["current"]==js["current"]
            assert all(k in js for k in ("tt","nodes","nps","timeMs","depth","seldepth","pv","score","mate"))
            x=embed(b,weights,b.turn)
            np.testing.assert_allclose(a["current"],readout(x,weights,b.turn),atol=.051)
            neural,rules,blend=a["blendCp"]
            factor=100 if b.turn else -100
            assert abs(neural-factor*score(x,weights)[0])<.502 and int((neural+rules)/2)==blend
            assert occlusion["model"]==url.split("=")[1] and occlusion["currentCp"]==neural
            piece_rows=occlusion["pieces"]
            assert {r["square"] for r in piece_rows}=={chess.square_name(s) for s in b.piece_map()}
            for r in piece_rows:
                assert set(r)=={"square","piece","currentCp"}
                masked=b.copy(stack=False)
                piece=masked.remove_piece_at(chess.parse_square(r["square"]))
                assert piece.symbol()==r["piece"]
                raw=factor*score(embed(masked,weights,b.turn),weights)[0]
                assert abs((neural-r["currentCp"])-raw)<.502
                pieces+=1
            answer=exe.play(b,chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
            native=json.loads(answer.info["string"].removeprefix("jepa "))
            assert native["blendCp"]==js["blendCp"],(i,native,js)
            assert answer.move.uci()==play["move"],(i,b.fen(),answer.move,play)
            assert [move.uci() for move in answer.info["pv"]]==js["pv"],(i,answer.info["pv"],js["pv"])
            assert all(js[k]==answer.info[k] for k in ("nodes","depth","seldepth"))
            value=answer.info["score"].pov(b.turn)
            assert (value.score(),value.mate())==(js["score"],js["mate"])
    finally:
        exe.quit()
    print("Verified",model.relative_to(ROOT),len(boards),"native searches including scores, PV and depth,",pieces,"piece occlusions.")


if __name__=="__main__":
    if not __debug__: raise RuntimeError("Verification requires Python assertions")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark",action="store_true",help="Also verify the actual public Benchmark-384.nnue")
    args=parser.parse_args()
    controls()
    benchmark_route()
    parity()
    if args.benchmark:
        parity(benchmark=True)
