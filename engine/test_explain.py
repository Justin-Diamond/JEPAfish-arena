"""Check browser diagnostics against native search and independent feature sums."""

import json

import chess
import chess.engine
import numpy as np
from test_engine import CASES, PREDICTOR, embed, forecast, score, unpack
from test_flex6_release import horizon, positions
from test_web import BROWSER, ROOT, run_worker

NODES = 8000


def check_features(board, report, weights, predictors):
    """Rebuild both views from the remaining rows, including when masking a king."""
    features, bias, *_ = weights
    h = horizon(board)
    assert report["horizon"] == h
    start = (h - 4) * 2
    head = predictors[start : start + 4]
    sign = 100 if board.turn else -100

    def values(x):
        neural = [score(x, weights)[0], score(forecast(x, head), weights)[0]]
        return np.clip(sign * np.array(neural), -20000, 20000)

    full = np.array([report["currentCp"], report["forecastCp"]])
    np.testing.assert_allclose(full, values(embed(board, weights, board.turn)), atol=0.501)
    pieces = report["pieces"]
    assert len(pieces) == len(board.piece_map())
    assert {item["square"]: item["piece"] for item in pieces} == {
        chess.square_name(s): p.symbol() for s, p in board.piece_map().items()
    }
    for item in pieces:
        masked = chess.parse_square(item["square"])
        views = []
        for color in (board.turn, not board.turn):
            indices = [
                (piece.piece_type - 1 + 6 * (piece.color != color)) * 64 + (sq if color else sq ^ 56)
                for sq, piece in board.piece_map().items()
                if sq != masked
            ]
            views.append(np.clip(features[indices].sum(axis=0) + bias, 0, 1))
        contribution = np.array([item["currentCp"], item["forecastCp"]])
        np.testing.assert_allclose(full - contribution, values(np.concatenate(views)), atol=0.501)
        assert item["swingCp"] == item["forecastCp"] - item["currentCp"]


def check_search(uci, board, result, mode):
    actual = result["info"]
    assert actual["mode"] == mode and actual["nodes"] <= NODES
    assert actual["predictions"] == (board.legal_moves.count() if mode == "foresight" else 0)
    uci.configure({"Mode": mode})
    native = uci.play(board, chess.engine.Limit(nodes=NODES), game=object(), info=chess.engine.INFO_ALL)
    info = native.info
    telemetry = json.loads(info["string"].removeprefix("jepa "))
    score_stm = info["score"].pov(board.turn)
    assert (actual["score"], actual["mate"]) == (score_stm.score(), score_stm.mate())
    assert native.move.uci() == result["move"]
    assert [m.uci() for m in info["pv"]] == actual["pv"]
    for key in ("depth", "nodes", "seldepth"):
        assert actual[key] == info[key]
    for key in ("mode", "horizon", "blendCp", "forecastBiasCp", "forecastDeltaCp", "predictions"):
        assert actual.get(key) == telemetry.get(key)


def main():
    model = BROWSER / "JEPAfish-v1.nnue"
    local = ROOT / "models/JEPAfish-v1.nnue"
    assert model.read_bytes() == local.read_bytes()
    assert model.with_suffix(".nnue.pred").read_bytes() == local.with_suffix(".nnue.pred").read_bytes()
    weights = unpack(model, [(768, 256), (256,), (9, 512), (9,)])
    predictors = unpack(str(model) + ".pred", PREDICTOR * 3)
    boards = [chess.Board(fen) for fen in CASES] + positions()
    inputs = []
    for board in boards:
        position = {"fen": board.fen(), "moves": [m.uci() for m in board.move_stack]}
        inputs.extend(
            [
                {**position, "type": "explain", "nodes": 256},  # The diagnostic budget is fixed.
                {**position, "type": "evaluate"},
                {**position, "type": "go", "nodes": NODES},
            ]
        )
    answers = run_worker(inputs)
    checked = changed = 0
    assert {horizon(board) for board in boards} == {4, 6, 8}
    assert {board.turn for board in boards} == {chess.WHITE, chess.BLACK}
    uci = chess.engine.SimpleEngine.popen_uci(str(ROOT / "engine/jepa.exe"))
    try:
        uci.configure({"Model": str(local)})
        for i, board in enumerate(boards):
            report, static, after = answers[i * 3 : i * 3 + 3]
            assert report["type"] == "explanation" and report["id"] == 3 * i
            assert report["fen"] == board.fen() and report["nodes"] == NODES
            assert report["currentCp"] == static["info"]["blendCp"][0]
            assert report["forecastCp"] == static["info"]["forecastValueCp"]
            assert static["info"]["mode"] == "foresight"
            check_features(board, report, weights, predictors)
            checked += len(report["pieces"])
            on, off = report["withForecast"], report["withoutForecast"]
            check_search(uci, board, on, "foresight")
            check_search(uci, board, off, "tuned")
            changed += on["move"] != off["move"]
            for key in ("current", "forecast", "blendCp", "horizon"):
                assert on["info"][key] == off["info"][key] == static["info"][key]
            assert after["move"] == on["move"]
            for k, v in on["info"].items():
                if k not in ("nps", "timeMs"):
                    assert after["info"][k] == v
    finally:
        uci.quit()

    bad = run_worker(
        [
            {"type": "explain", "fen": "invalid"},
            {"type": "explain", "fen": "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"},
            {"type": "explain", "fen": chess.STARTING_FEN, "moves": ["e2e4"]},
        ]
    )
    assert all(r["type"] == "error" for r in bad)
    unsupported, baseline = run_worker(
        [
            {"type": "explain", "fen": chess.STARTING_FEN},
            {"type": "go", "fen": chess.STARTING_FEN, "nodes": NODES},
        ],
        baseline=True,
    )
    assert unsupported["type"] == "error" and "JEPAfish" in unsupported["message"]
    assert baseline["type"] == "bestmove" and baseline["info"]["mode"] == "tuned"
    print(
        f"Verified {checked} feature masks and both searches on {len(boards)} boards. "
        f"Forecast scoring changed {changed} moves."
    )


if __name__ == "__main__":
    main()
