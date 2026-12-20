"""Verify and publish one annotated main JEPAfish win per featured opponent."""
import argparse
import gzip
import io
import json
from html import escape
from pathlib import Path

import chess.pgn
import chess.svg

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "best-games.json"
GAMES = [
    (635, 87, 82, "Berserk 14", "Two queens from the same square",
     "The push f5+ uncovers a rook check and attacks the bishop on e6. JEPAfish gives up the rook to promote on e8. Eleven moves later a second pawn promotes there and protects the first queen as it delivers mate."),
    (632, 44, 75, "NNUE Benchmark", "One queen, two duties",
     "White’s queen guards both d4 and f1. JEPAfish sacrifices its queen on d4 to draw the defender away from f1, where the rook enters with check. The knight on c4 covers b2."),
    (637, 68, 51, "Smallbrain 7", "The bishop clears the h-file",
     "The bishop checks on h2, then steps to g3. That opens the h-file for the queen and guards f2, the mating square. White has just one legal reply to each check."),
    (652, 65, 68, "Weiss 2", "A pawn delivers mate",
     "Pushing the e-pawn opens the queen’s diagonal. If Black takes the rook on f8, the pawn promotes with mate. The king runs instead, and a two-square pawn push ends the chase."),
    (639, 91, 22, "TinyPawn Goliath", "A queen sacrifice on move twelve",
     "The queen draws the king onto h7. The rook swings across from e5, the knight on e7 covers g8 and g6, and Black’s own pawn blocks g7."),
    (634, 37, 28, "Arasan 26.1", "Two pins save both bishops",
     "With both bishops attacked, JEPAfish plays Qg6. The f7 pawn is pinned by the bishop on c4. The queen now pins g7, protecting the bishop on h6. Taking the other bishop allows Qxg7 mate."),
]


def collect():
    data = []
    pool = json.loads((ROOT / "public/arena384/field.json").read_bytes())
    matches = {t['id']:t for t in pool['matches']}
    for test, game, ply, opponent, title, note in GAMES:
        path = ROOT / f"public/arena384/{test}-{(game-1)//10}.bin"
        games = json.loads(gzip.decompress(path.read_bytes()))
        item = next(row for row in games if row['gameNumber'] == game and row['testId'] == test)
        g = chess.pgn.read_game(io.StringIO(item["pgn"]))
        assert g and not g.errors and g.end().board().is_checkmate()
        match = matches[test]
        player = 'Super JEPAfish'
        assert match['dev'] == player
        white = g.headers['White'] == player
        assert g.headers["White" if white else "Black"] == player
        assert g.headers["Result"] == ("1-0" if white else "0-1")
        assert g.headers["Black" if white else "White"] == {
            'NNUE Benchmark': 'Benchmark NNUE'
        }.get(opponent,opponent)
        moves = list(g.mainline_moves())
        board = g.board()
        for m in moves[:ply]:
            board.push(m)
        assert board.turn == white
        line = board.variation_san(moves[ply:ply+(7 if test == 634 else 9)]).replace("... ", "…")
        if test == 634:
            fork = board.copy()
            fork.push_san("Qg6")
            assert all(fork.is_pinned(chess.BLACK,sq) for sq in (chess.F7, chess.G7))
            fork.push_san("bxc4")
            fork.push_san("Qxg7#")
            assert fork.is_checkmate()
        if test == 635:
            end = g.end().parent.parent.parent.parent.parent.board()
            line += "   …   " + end.variation_san(moves[-5:])
        data.append(dict(test=test, game=game, ply=ply, opponent=opponent, title=title,
                         note=note, color="White" if white else "Black", fen=board.fen(),
                         move=moves[ply].uci(), line=line,
                         record=[match[k] for k in ('w','d','l')]))
    return data


def panel(v, feature=False):
    board = chess.Board(v["fen"])
    m = chess.Move.from_uci(v["move"])
    picture = chess.svg.board(board,arrows=[(m.from_square,m.to_square)],size=270,
                              orientation=board.turn, colors={"square light":"#f3e1c0","square dark":"#b48860"})
    start = f'./?test={v["test"]}&amp;game={v["game"]}&amp;ply={v["ply"]}'
    opp = escape(v['opponent'])
    summary = "–".join(str(x) for x in v["record"])
    prefix = f'{opp} · JEPAfish as {v["color"]}'
    info = ""
    if feature:
        info = """<p>Before 42.Nh4+, the evaluator put White 1.24 pawns behind. A depth-ten search gave White a 4.83-pawn advantage. Stockfish 19, analyzing three candidates at depth 24, scored 42.Nh4+ at +8.41 and its next choice at 0.00.</p>"""
    return f"""<figure class="boards highlight">{picture}<div><h3>{escape(v['title'])}</h3>
    <p class="byline">{prefix} · {summary}</p>
    <p>{escape(v['note'])}</p><p class="big">{escape(v['line'])}</p>{info}
    <a href="{start}">Replay game {v['game']}</a> · <a href="./?games={v['test']}">All 100 games</a></div></figure>"""


def report_games():
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    assert [r['test'] for r in data] == [r[0] for r in GAMES]
    return panel(data[0],True) + """</section><section class="full best-gallery" id="best-games">
    <h2>Best Games</h2><p class=caption>Each diagram faces JEPAfish, with the arrow marking its next move. Records give wins, draws and losses from JEPAfish’s side. These are selected wins. They cannot isolate the effect of the predictor. <a href="./?games=best">Open the library</a></p>""" + "".join(panel(r) for r in data[1:]) + """
    <p class=caption>Unrestricted Stockfish 19 won all 100 games against JEPAfish. The separate strength-limited calibration games do not count toward this library or the standings.</p>"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    out = collect()
    if cli.parse_args().check:
        assert out == json.loads(OUTPUT.read_bytes())
    else:
        OUTPUT.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n", encoding="utf-8",newline="\n")
    print("Verified",len(out),"JEPAfish wins from the archived PGNs.")
