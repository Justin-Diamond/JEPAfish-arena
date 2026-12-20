"""One-worker, cold-search review of JEPAfish wins in OpenBench calibration match 274."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path

import chess
import chess.engine
import chess.pgn


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS = ROOT / "runs"
STOCKFISH = ROOT / ".rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe"
TEST = 274
SCREEN = 60000
DEEP = 600000
OPTIONS = {"Threads": 1, "Hash": 16, "UCI_LimitStrength": False, "Skill Level": 20}
FEATURE = (22, 53)
REVIEW = HERE / "wins.json"
PGN = HERE / "wins.pgn"
HIGHLIGHTS = {22: (49, 50, 51, 52, 53, 55, 57), 10: (37, 39)}
WINNERS = (4, 7, 10, 22, 23, 25, 37, 57, 61, 70, 79, 85, 96, 97)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inputs():
    manifest = RUNS / f"match-{TEST}.json"
    d = json.loads(manifest.read_bytes())
    r, c = d["results"], d["config"]
    assert (r["id"], r["dev"], r["base"], r["games"], r["wins"], r["draws"], r["losses"]) == (
        TEST, "JEPAfish", "Stockfish 19 (2800)", 100, 14, 10, 76)
    assert not r["error"] and c["movetime"] == 20 and c["dev_mode"] == "foresight"
    assert c["base_config"] == dict(Threads=1, Hash=16, UCI_LimitStrength=True, UCI_Elo=2800)
    files = dict(dev=ROOT / "models/JEPAfish-v1.nnue", dev_pred=ROOT / "models/JEPAfish-v1.nnue.pred",
                 book=ROOT / "bench/final50.txt", base=STOCKFISH)
    assert all(sha(p) == d["sha256"][k] for k,p in files.items())
    winners = [i for i,v in enumerate([v for p in d["pairs"] for v in p["dev_points"]], 1) if v == 1]
    assert tuple(winners) == WINNERS
    games = {}
    for number in winners:
        path = RUNS / f"replays/{TEST}-{number}.json"
        replay = json.loads(path.read_bytes())
        text = replay["pgn"]
        game = chess.pgn.read_game(io.StringIO(text))
        white = bool(number % 2)
        assert game is not None and not game.errors
        assert replay["gameNumber"] == number and replay["testId"] == TEST
        assert game.headers["Event"] == f"OpenBench {TEST}" and int(game.headers["Round"]) == number
        assert game.headers["White" if white else "Black"] == r["dev"]
        assert game.headers["Black" if white else "White"] == r["base"]
        assert game.headers["Opening"] == d["pairs"][(number-1)//2]["opening"]
        board, positions = game.board(), {}
        for ply, move in enumerate(game.mainline_moves()):
            assert move in board.legal_moves
            info = replay["frames"][ply]["engines"][ply % 2]
            if info:
                assert info["ply"] == ply
                assert info["mode"] == ("foresight" if white == board.turn else "external")
                positions[ply] = (board.copy(), move, info)
            board.push(move)
        assert len(replay["frames"]) == board.ply()+1 and board.is_checkmate()
        assert board.result() == game.headers["Result"] == ("1-0" if white else "0-1")
        games[number] = dict(game=number, color="White" if white else "Black", opening=game.headers["Opening"],
            plies=board.ply(), result=board.result(), final=game.end().san(), positions=positions,
            replaySha256=sha(path), pgn=text)
    return games, d


def evaluate(engine, board, limit, moves=None):
    # python-chess supplies the complete history and resets the engine for every search.
    analysis = engine.analyse(board, chess.engine.Limit(nodes=limit), game=object(), root_moves=moves,
        info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC | chess.engine.INFO_PV)
    pv = analysis["pv"]
    assert pv[0] in board.legal_moves and (moves is None or pv[0] in moves)
    score = analysis["score"].pov(board.turn)
    return dict(uci=pv[0].uci(), san=board.san(pv[0]), cp=score.score(), mate=score.mate(),
                depth=analysis["depth"], nodes=analysis["nodes"], pv=board.variation_san(pv))


def analyze(engine, game, ply, budget):
    board, played, info = game["positions"][ply]
    best = evaluate(engine, board, budget)
    fixed = evaluate(engine, board, budget, [played])
    answer = dict(ply=ply, fen=board.fen(), legal=board.legal_moves.count(), played=fixed, best=best,
                  agreement=best["uci"] == fixed["uci"])
    if budget == DEEP:
        answer["recorded"] = info
        other = [m for m in board.legal_moves if m != played]
        if other and (game["game"], ply) in {(22,53), (22,55), (10,37)}:
            answer["excludingPlayed"] = evaluate(engine, board, budget, other)
    return answer


def sample(game):
    """Five evenly spaced earlier turns plus the final three JEPAfish moves."""
    turns = [ply for ply, (_, _, info) in game["positions"].items() if info["mode"] == "foresight"]
    assert len(turns) >= 8
    return [turns[round(i*(len(turns)-4)/4)] for i in range(5)] + turns[-3:]


def run():
    games, manifest = inputs()
    target = RUNS / "featured-274"
    target.mkdir(parents=True, exist_ok=True)
    versions = dict(stockfish=manifest["sha256"]["base"], pythonChess=chess.__version__)
    kwargs = {"creationflags": 0x4000} if os.name == "nt" else {}  # BELOW_NORMAL_PRIORITY_CLASS
    with chess.engine.SimpleEngine.popen_uci(str(STOCKFISH), cwd=str(STOCKFISH.parent), timeout=300, **kwargs) as engine:
        assert engine.id["name"] == "Stockfish 19"
        engine.configure(OPTIONS)
        def check(number, ply, budget):
            game = games[number]
            path = target / f"{number}-{ply}-{budget}.json"
            meta = dict(game=number, ply=ply, budget=budget, replaySha256=game["replaySha256"], **versions)
            if path.is_file():
                record = json.loads(path.read_bytes())
                if all(record["meta"][k] == v for k,v in meta.items()):
                    return record["review"]
            result = analyze(engine, game, ply, budget)
            path.write_text(json.dumps(dict(meta=meta, review=result), allow_nan=False), encoding="utf8")
            return result

        for number, plies in HIGHLIGHTS.items():
            game = games[number]
            game["deeper"] = []
            for ply in plies:
                item = check(number, ply, DEEP)
                game["deeper"].append(item)
                print("deep", number, ply, item["best"]["san"], item["played"]["san"], flush=True)
        for number in WINNERS:
            game = games[number]
            rows = [check(number, ply, SCREEN) for ply in sample(game)]
            game["screen"] = rows
            game["agreement"] = sum(r["agreement"] for r in rows)
            game["decisions"] = len(rows)
            print("screen", number, game["agreement"], game["decisions"], flush=True)
    return games, manifest


def verify(data, pgn):
    assert data["test"] == TEST and data["feature"] == dict(game=22, ply=53)
    assert data["pgnSha256"] == hashlib.sha256(pgn).hexdigest()
    assert data["review"]["options"] == OPTIONS
    assert (data["review"]["screenNodeLimit"], data["review"]["deepNodeLimit"]) == (SCREEN, DEEP)
    text = io.StringIO(pgn.decode("utf8"))
    assert [row["game"] for row in data["wins"]] == list(WINNERS)
    for item in data["wins"]:
        n = item["game"]
        g = chess.pgn.read_game(text)
        assert g and not g.errors and g.headers["Event"] == f"OpenBench {TEST}"
        assert g.headers[item["color"]] == "JEPAfish"
        assert g.headers["Black" if item["color"] == "White" else "White"] == "Stockfish 19 (2800)"
        assert int(g.headers["Round"]) == n and g.headers["Opening"] == item["opening"]
        assert g.headers["Result"] == item["result"] == ("1-0" if n%2 else "0-1")
        moves = list(g.mainline_moves())
        assert len(moves) == item["plies"] and g.end().san() == item["final"]
        board = g.board()
        replay = {}
        for i, move in enumerate(moves):
            replay[i] = board.copy(stack=False)
            assert move in board.legal_moves
            board.push(move)
        assert board.is_checkmate() and board.result() == item["result"]
        rows = item["screen"]
        assert len(rows) == len({r["ply"] for r in rows}) == item["decisions"] == 8
        assert all(replay[r["ply"]].turn == bool(n%2) for r in rows)
        assert item["agreement"] == sum(r["agreement"] for r in rows)
        deep = item.get("deeper", [])
        assert tuple(r["ply"] for r in deep) == HIGHLIGHTS.get(n, ())
        for r in rows + deep:
            b = replay[r["ply"]]
            assert r["fen"] == b.fen() and r["legal"] == b.legal_moves.count()
            assert moves[r["ply"]].uci() == r["played"]["uci"]
            assert r["agreement"] == (r["best"]["uci"] == r["played"]["uci"])
            for k in ("best", "played", "excludingPlayed"):
                if k not in r:
                    continue
                a = r[k]
                assert a["nodes"] > 0 and a["depth"] > 0
                assert (a["mate"] is None) != (a["cp"] is None)
                m = b.parse_san(a["san"])
                assert m.uci() == a["uci"]
                if k == "excludingPlayed":
                    assert m != moves[r["ply"]]
                pv = b.copy(stack=False)
                line = []
                for token in a["pv"].split():
                    if not token[0].isdigit():
                        line.append(pv.push_san(token))
                assert line and line[0] == m
        if n == FEATURE[0]:
            x = {r["ply"]: r for r in deep}
            assert replay[54].legal_moves.count() == replay[56].legal_moves.count() == 1
            assert replay[53].variation_san(moves[53:]) == x[53]["recorded"]["pv"]
            assert x[53]["recorded"]["forecastBiasCp"] == 0
            for ply, distance in ((53,3), (55,2), (57,1)):
                assert x[ply]["agreement"]
                assert all(x[ply][k]["mate"] == distance for k in ("best", "played"))
    assert chess.pgn.read_game(text) is None


def export(games, manifest):
    pgn = ("\n\n".join(g["pgn"].strip() for g in games.values()) + "\n").encode("utf8")
    d = dict(test=TEST, feature=dict(game=FEATURE[0],ply=FEATURE[1]), match=manifest["results"],
             opponentOptions=manifest["config"]["base_config"], requestedMs=20,
             matchSha256=manifest["sha256"], pgn=PGN.name, pgnSha256=hashlib.sha256(pgn).hexdigest(),
             review=dict(judge="Stockfish 19", options=OPTIONS, pythonChess=chess.__version__,
                         screenNodeLimit=SCREEN, deepNodeLimit=DEEP,
                         method="Five evenly spaced earlier JEPAfish decisions and the last three in every win. "
                                "Selected tactics in games 22 and 10 checked at the deeper limit. "
                                "Fresh search with move history for each unrestricted and forced choice.",
                         perspective="Search cp and mate are from the mover's perspective. Recorded engine fields "
                                     "use White's perspective. Ply counts moves already played."),
             wins=[{k:v for k,v in g.items() if k not in ("positions", "pgn")} for g in games.values()])
    verify(d, pgn)
    PGN.write_bytes(pgn)
    REVIEW.write_text(json.dumps(d, ensure_ascii=False, allow_nan=False, indent=2)+"\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Validate the published PGN and JSON without an engine.")
    if not parser.parse_args().verify:
        export(*run())
    verify(json.loads(REVIEW.read_bytes()), PGN.read_bytes())
    print("Verified 14 checkmates, 112 sampled decisions and nine deeper checks.")
