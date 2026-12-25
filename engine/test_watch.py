"""Verify Watch variation and unmodified scores on the local browser builds."""
from collections import Counter

import chess

from test_web384 import call


def check(path):
    board = chess.Board()
    for move in "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5".split():
        board.push_uci(move)
    plain = dict(type="go", fen=chess.STARTING_FEN, moves=[], nodes=8000)
    later = dict(type="go", fen=board.fen(), moves=[m.uci() for m in board.move_stack], nodes=8000)
    requests = [plain] + [dict(plain, openingSeed=i) for i in range(1, 65)]
    items = call(requests + [plain, later, dict(later, openingSeed=12)], path)
    # A new request must not inherit randomness from the previous search.
    for a, b in [(items[0], items[-3]), (items[-1], items[-2])]:
        for key in ("score", "pv", "depth", "nodes", "mate", "blendCp"):
            assert a["info"].get(key) == b["info"].get(key), (path, a, b)
        assert not a["info"].get("openingVariation") and not b["info"].get("openingVariation")
    choices = Counter(r["move"] for r in items[1:-3])
    assert len(choices) > 1, choices
    for r in items[1:-3]:
        assert r["info"]["openingVariation"] and r["info"]["pv"][0] == r["move"], r
        chess.Board().parse_uci(r["move"])
        if "searchless" in path:
            assert r["info"]["score"] == r["info"]["chosen"]["blendedCp"]
    print(path, choices)


if __name__ == "__main__":
    for worker in (
        "engine/worker.js?model=jepafish", "engine/worker.js?model=384",
        "opponents/worker.js?engine=baseline", "opponents/compact/worker.js?model=classical",
        "opponents/compact/worker.js?model=searchless",
    ):
        check(worker)


def test_challenge_openings():
    """Tiny challengers vary their own searches, with no book or post-opening noise."""
    for name in ("guppy", "minnow"):
        path = "engine/worker.js?model=" + name
        board = chess.Board()
        for move in (None, "e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"):
            if move:
                board.push_uci(move)
            if 1 < board.ply() < 6:
                continue
            pos = dict(type="go", fen=board.fen(), moves=[m.uci() for m in board.move_stack], nodes=12000)
            plain, watch, *games = call([pos, dict(pos, openingSeed=7)] + [
                dict(pos, challenge=True, openingSeed=i) for i in range(1, 33 if board.ply()<6 else 2)
            ], path)
            assert not watch["info"].get("openingVariation")
            if board.ply() >= 6:
                assert not games[0]["info"].get("openingVariation")
                assert games[0]["move"] == plain["move"]
                continue
            assert len({r["move"] for r in games}) > 1
            for r in games:
                assert r["info"]["openingVariation"]
                assert r["info"]["pv"][0] == r["move"]
                board.parse_uci(r["move"])
