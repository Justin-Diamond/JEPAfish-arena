"""Compare both browser workers with native search and independent static readouts."""

import json
from pathlib import Path
import subprocess

import chess
import chess.engine

from test_engine import PREDICTOR, embed, forecast, score, unpack
from test_flex6_release import horizon, positions

ROOT = Path(__file__).resolve().parents[1]
BROWSER = ROOT / "public/engine"
PORTABLE = ROOT / "release/JEPAfish-v1"

# A minimal worker host. Use local-file reads in place of HTTP fetches.
HOST = r"""
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { runInThisContext } from 'node:vm';
const url = new URL(process.argv[1], pathToFileURL('public/'));
const responses = [];
globalThis.self = { location: url, postMessage: msg => responses.push(msg) };
globalThis.fetch = async location => new Response(readFileSync(location));
globalThis.importScripts = name => runInThisContext(readFileSync(new URL(name, url), 'utf8'));
await import(url.href);
for (const data of JSON.parse(readFileSync(0, 'utf8'))) await self.onmessage({ data });
console.log(JSON.stringify(responses));
"""


def run_worker(inputs, baseline=False):
    uri = "opponents/worker.js?engine=baseline" if baseline else "engine/worker.js"
    inputs = [{"type":"go", **request, "id":i} for i,request in enumerate(inputs)]
    result = subprocess.run(
        ["node", "--input-type=module", "-e", HOST, uri], cwd=ROOT, text=True,
        input=json.dumps(inputs), capture_output=True, check=True, timeout=60,
    )
    ready, *responses = json.loads(result.stdout)
    assert ready == {"type": "ready"}
    assert [r["id"] for r in responses] == list(range(len(inputs)))
    return responses


def main():
    for name in ("JEPAfish-v1.nnue", "JEPAfish-v1.nnue.pred", "chess-library-LICENSE.txt"):
        assert (BROWSER / name).read_bytes() == (PORTABLE / name).read_bytes()
    for suffix in (".nnue", ".nnue.pred"):
        assert (BROWSER / f"JEPAfish-v1{suffix}").read_bytes() == (ROOT / f"models/JEPAfish-v1{suffix}").read_bytes()
    assert (ROOT / "public/opponents/hq-baseline.nnue").read_bytes() == (ROOT / "models/million-baseline.nnue").read_bytes()
    check_headless()
    for baseline in [False, True]:
        check(baseline)


def check_headless():
    def cli(*args, should_fail=False):
        result = subprocess.run(
            ["node", str(ROOT / "engine/headless.mjs"), *args], cwd=ROOT / "engine",
            text=True, capture_output=True, timeout=30,
        )
        if should_fail:
            assert result.returncode and not result.stdout and "JEPAfish:" in result.stderr
            return
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    board = positions()[0]
    moves = [m.uci() for m in board.move_stack]
    result = cli(*moves)
    worker = run_worker([dict(moves=moves, nodes=8000)])[0]
    assert result["move"] == worker["move"]
    for key in ("score", "pv", "depth", "nodes", "horizon", "forecast", "current"):
        assert result["info"][key] == worker["info"][key]
    static = cli("--evaluate", "--fen", board.fen())
    assert static["type"] == "evaluation" and static["info"]["forecast"] == result["info"]["forecast"]
    explanation = cli("--explain", *moves)
    assert explanation["type"] == "explanation" and explanation["nodes"] == 8000
    assert explanation["withForecast"]["move"] == result["move"]
    assert board.parse_uci(explanation["withoutForecast"]["move"]) in board.legal_moves
    assert len(explanation["pieces"]) == len(board.piece_map())
    assert cli("--ms", "500", "f2f3", "e7e5", "g2g4")["move"] == "d8h4"
    for args in (["--nodes", "0"], ["--ms", "20", "--nodes", "8000"], ["e2e5"], ["--fen", "invalid"]):
        cli(*args, should_fail=True)
    print("Headless worker matched browser analysis and passed CLI checks.")


def check(baseline):
    mode = "tuned" if baseline else "foresight"
    model = ROOT / "models/million-baseline.nnue" if baseline else BROWSER / "JEPAfish-v1.nnue"
    weights = unpack(model, [(768,256), (256,), (9,512), (9,)])
    if not baseline:
        heads = unpack(str(model)+".pred", PREDICTOR*3)
    boards = positions()
    probes = [dict(fen=b.fen(), moves=[m.uci() for m in b.move_stack], nodes=8000) for b in boards]
    other = [
        dict(moves=["e2e5"]), dict(fen="not a FEN"), dict(fen=chess.STARTING_FEN, moves=["e2e4"]),
        dict(moves=["g1f3", "g8f6", "f3g1", "f6g8"] * 2),
        dict(fen="8/8/8/8/8/8/8/8 w - - 0 1"),
        dict(moves=["f2f3", "e7e5", "g2g4"], ms=100),
        dict(fen="4k3/P7/8/8/8/8/8/4K3 w - - 0 1", ms=100),
        dict(fen=chess.STARTING_FEN, ms=100),
    ]
    terminal = [
        dict(moves=["f2f3", "e7e5", "g2g4", "d8h4"]),
        dict(moves=["g1f3", "g8f6", "f3g1", "f6g8"] * 2),
        dict(fen="4k3/8/8/8/8/8/8/4K3 w - - 0 1"),
        dict(fen="7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"),
    ]
    statics = [dict(type="evaluate", **r) for r in terminal + probes]
    results = run_worker(statics + probes + other, baseline)
    for result in results[:len(terminal)]:
        assert result["type"] == "evaluation" and result["info"]["terminal"]
        assert set(result["info"]) == {"mode", "current", "blendCp", "terminal"}
    evaluations = results[len(terminal):len(statics)]
    responses = results[len(statics):len(statics)+len(probes)]
    checks = results[-len(other):]
    assert all(r["type"] == "error" for r in checks[:5])
    assert checks[5]["move"] == "d8h4" and checks[5]["info"]["mate"] == 1
    for request, result in zip(other[6:], checks[6:]):
        board = chess.Board(request["fen"])
        assert result["type"] == "bestmove" and board.parse_uci(result["move"]) in board.legal_moves
    exe = ROOT / "engine/jepa.exe" if baseline else PORTABLE / "JEPAfish-v1.exe"
    uci = chess.engine.SimpleEngine.popen_uci(str(exe))
    moves = scores = lines = 0
    try:
        if baseline:
            uci.configure({"Model":str(model), "Mode":mode})
        for board, response, static in zip(boards, responses, evaluations, strict=True):
            assert response["type"] == "bestmove", (board.fen(), response)
            js = response["info"]
            assert js["mode"] == mode and js["nodes"] <= 8000
            assert js["predictions"] == (0 if baseline else board.legal_moves.count())
            assert static["type"] == "evaluation"
            info = static["info"]
            assert info["mode"] == mode and not info["terminal"]
            assert info["current"] == js["current"] and info["blendCp"] == js["blendCp"]
            x = embed(board, weights, board.turn)
            scale = 100 if board.turn else -100
            neural, handcrafted, blend = info["blendCp"]
            assert abs(neural - scale*score(x, weights)[0]) <= .501
            assert blend == int((neural+handcrafted)/2)
            if baseline:
                assert not {"forecast","forecastValueCp","horizon"} & (js.keys() | info.keys())
            else:
                assert info["horizon"] == js["horizon"] == horizon(board)
                assert info["forecast"] == js["forecast"]
                offset = (horizon(board)-4)*2
                y = forecast(x, heads[offset:offset+4])
                assert abs(info["forecastValueCp"] - scale*score(y, weights)[0]) <= .501
            assert board.parse_uci(response["move"]) in board.legal_moves
            copy = board.copy()
            for move in js["pv"]:
                copy.push_uci(move)
            result = uci.play(board, chess.engine.Limit(nodes=8000), game=object(), info=chess.engine.INFO_ALL)
            native = json.loads(result.info["string"].removeprefix("jepa "))
            assert js.get("horizon") == native.get("horizon")
            for key in (["current"] if baseline else ["current", "forecast"]):
                for a, b in zip(js[key], native[key], strict=True):
                    assert all(abs(x-y) < .101 for x, y in zip(a, b, strict=True))
            moves += result.move.uci() == response["move"]
            search_score = result.info["score"].pov(board.turn)
            scores += (search_score.score(), search_score.mate()) == (js["score"], js["mate"])
            lines += [m.uci() for m in result.info["pv"]] == js["pv"]
    finally:
        uci.quit()
    print(f"{mode} matched {moves} moves, {scores} scores, {lines} PVs in {len(boards)} searches.")
    assert moves == scores == lines == len(boards)


if __name__ == "__main__":
    main()
