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
PUZZLE = (639, 91, 22, "TinyPawn Goliath", "A queen sacrifice on move twelve",
     "The queen draws the king onto h7. The rook swings across from e5, the knight on e7 covers g8 and g6, and Black’s own pawn blocks g7.")
GAMES = [
    (634, 37, 28, "Arasan 26.1", "Two pins save both bishops",
     "With both bishops attacked, JEPAfish plays 15.Qg6!! The f7 pawn is pinned by the bishop on c4. The queen now pins g7, protecting the bishop on h6. Taking the other bishop allows Qxg7 mate."),
    (635, 87, 82, "Berserk 14", "Two queens from the same square",
     "The push f5+ uncovers a rook check and attacks the bishop on e6. JEPAfish gives up the rook to promote on e8. Eleven moves later a second pawn promotes there and protects the first queen as it delivers mate."),
    (632, 44, 75, "NNUE Benchmark", "One queen, two duties",
     "White’s queen guards both d4 and f1. JEPAfish sacrifices its queen on d4 to draw the defender away from f1, where the rook enters with check. The knight on c4 covers b2."),
    (637, 68, 51, "Smallbrain 7", "The bishop clears the h-file",
     "The bishop checks on h2, then steps to g3. That opens the h-file for the queen and guards f2, the mating square. White has just one legal reply to each check."),
    (652, 65, 68, "Weiss 2", "A pawn delivers mate",
     "Pushing the e-pawn opens the queen’s diagonal. If Black takes the rook on f8, the pawn promotes with mate. The king runs instead, and a two-square pawn push ends the chase."),
    (639, 58, 111, "TinyPawn Goliath", "Three promotions in 70 moves",
     "In check, Black has two moves. After 56…Kf2? 57.Rxd2+ Kg3 58.Rxg2+, White wins the rook. JEPAfish plays 56…Ke2!, attacking the rook and guarding d1. The d-pawn promotes first, then the b- and h-pawns. Two queens finish the game."),
    (840, 34, 51, "Stockfish 19 (2400)", "Only a knight gives mate",
     "After 26…Bd5+, White has two legal replies. JEPAfish expected 27.Kf1 Qe1#. Stockfish played 27.Kh2 instead. Only 27…f1=N# mates immediately. Promoting to a queen would not even give check."),
    (684, 41, 15, "LeWM-Chess", "Mate on move nine",
     "In its shortest win over LeWM, JEPAfish needed only four moves after the opening book. White’s knight on f3 guards d1 and blocks the bishop on g4. After 9.Nxe5, the knight can no longer take the rook on d1, and the bishop prevents the king from taking it."),
]


def verify_finish(test, board, moves, item):
    if test not in (840, 684):
        return
    b = board.copy()
    pv = next(x["pv"] for changes in item["changes"] for _, x in changes if x and x.get("mode") == "super" and x["ply"] == b.ply())
    b.push(moves[b.ply()])
    def mates(pos):
        return [pos.san(m) for m in pos.legal_moves if pos.san(m).endswith("#")]
    if test == 840:
        assert "27. Kf1 Qe1#" in pv and len(moves)==54
        assert {b.san(m) for m in b.legal_moves} == {"Kf1", "Kh2"}
        branch = b.copy()
        branch.push_san("Kf1")
        assert mates(branch) == ["Qe1#"]
        b.push_san("Kh2")
        assert mates(b) == ["f1=N#"] and b.san(b.parse_san("f1=Q")) == "f1=Q"
    else:
        assert "9. O-O" in pv and b.is_legal(b.parse_san("O-O"))
        assert min(x["ply"] for changes in item["changes"] for _, x in changes
                   if x and x.get("mode") == "super" and x.get("pv")) == 11
        b.push_san("Nxe5")
        assert mates(b)==["Rxd1#"]
        wins=[]
        for i in range(10):
            for row in json.loads(gzip.decompress((ROOT/f"public/arena384/684-{i}.bin").read_bytes())):
                game = chess.pgn.read_game(io.StringIO(row["pgn"]))
                assert game and not game.errors
                if game.headers["Result"] == ("1-0" if game.headers["White"]=="Super JEPAfish" else "0-1"):
                    wins.append((game.end().ply(),row["gameNumber"]))
        assert len(wins)==99 and sorted(wins)[0]==(18,41) and sorted(wins)[1][0]>18


def collect():
    data = []
    pool = json.loads((ROOT / "public/arena384/field.json").read_bytes())
    matches = {t['id']:t for t in pool['matches']}
    for test, game, ply, opponent, title, note in [*GAMES, PUZZLE]:
        path = ROOT / f"public/arena384/{test}-{(game-1)//10}.bin"
        games = json.loads(gzip.decompress(path.read_bytes()))
        item = next(row for row in games if row['gameNumber'] == game and row['testId'] == test)
        g = chess.pgn.read_game(io.StringIO(item["pgn"]))
        assert g and not g.errors and g.end().board().is_checkmate()
        match = matches[test]
        player = 'Super JEPAfish'
        assert player in (match['dev'],match['base'])
        order = ('w','d','l') if match['dev']==player else ('l','d','w')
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
        verify_finish(test, board, moves, item)
        line = board.variation_san(moves[ply:ply+(7 if test == 634 else 9)]).replace("... ", "…")
        if test == 639 and game == 58:
            assert len(moves)==140 and {board.san(m) for m in board.legal_moves} == {"Ke2","Kf2"}
            assert [i for i,m in enumerate(moves,1) if m.promotion] == [114,124,136]
            branch=board.copy()
            for san in ("Kf2","Rxd2+","Kg3","Rxg2+"):
                assert branch.san(branch.parse_san(san)) == san
                branch.push_san(san)
            line = board.variation_san(moves[ply:116]).replace("... ", "…") + "  …  70…Qa5#"
        if test == 634:
            assert line.startswith("15. Qg6 ")
            line = line.replace("15. Qg6 ", "15. Qg6!! ", 1)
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
                         record=[match[k] for k in order]))
    return data


def panel(v):
    board = chess.Board(v["fen"])
    m = chess.Move.from_uci(v["move"])
    picture = chess.svg.board(board,arrows=[(m.from_square,m.to_square)],size=270,
                              orientation=board.turn, colors={"square light":"#f3e1c0","square dark":"#b48860"})
    start = f'./?test={v["test"]}&amp;game={v["game"]}&amp;ply={v["ply"]}'
    opp = "Stockfish 19 (2,400 setting)" if v["test"] in (840,876) else "Leela Chess Zero" if v["test"]==875 else escape(v["opponent"])
    summary = "–".join(str(x) for x in v["record"])
    prefix = f'{opp} ({v["elo"]:,}{v.get("mark","")}) · {v.get("engine","JEPAfish")} as {v["color"]}'
    archive = f'./?games={v["test"]}'
    if "engine" in v:
        start = f'./?games=best&amp;highlight={v["test"]}&amp;game={v["game"]}'
        archive = f'./{v["test"].split("-")[0]}/games.pgn.gz'
    return f"""<figure class="boards highlight">{picture}<div><h3>{escape(v['title'])}</h3>
    <p class="byline">{prefix} · {summary}</p>
    <p>{escape(v['note'])}</p><p class="big">{escape(v['line'])}</p>
    <a href="{start}">Replay game {v['game']}</a> · <a href="{archive}">{"Event PGN" if "engine" in v else "All 100 games"}</a></div></figure>"""


def report_games():
    main = json.loads((ROOT/"best-games-long.json").read_bytes())
    notes = {880:"Black’s passed pawn protects d1. Giving up the queen on a1 draws White’s queen away from c1 and clears the way for promotion.",
             877:"White offers the knight to bring the queen to f3. The e-pawn then clears the f-file with two captures, revealing check.",
             876:"The rook alternates direct checks with discovered checks from the bishop. Black has only one reply to each of the first five checks.",
             875:"The knight attacks the queen. Taking it opens the d-file for White’s queen and rook."}
    ratings = {r["name"]:r["elo"] for r in json.loads((ROOT/"public/arena384/rated-field.json").read_bytes())["rows"]}
    ratings["NNUE Benchmark"] = ratings["Classic Benchmark NNUE"]
    for g in main:
        g["elo"] = ratings[g["opponent"]]
        g["note"] = ("The knight attacks a2. Taking it draws the bishop off the a3–c1 diagonal, letting the rook pin White’s queen." if (g["test"],g["game"]) == (877,78) else notes.get(g["test"],g["note"]))
    gallery = """<section class="full best-gallery" id="best-games">
    <h2>Best Games · Main Arena</h2><p class="caption">Eight <a href="./?games=best">Main Arena</a> wins by JEPAfish (2,709). Parentheses give opponent Elo. Records show wins, draws and losses from JEPAfish’s perspective. <a href="./?games=best&amp;event=speed">Eight Speed Chess wins</a></p>""" + "".join(panel(r) for r in main) + "</section>"
    speed = json.loads(OUTPUT.read_bytes())
    ratings = {r["name"]:r["elo"] for r in json.loads((ROOT/"public/arena384/rated-speed-field.json").read_bytes())["rows"]}
    ratings["NNUE Benchmark"] = ratings["Classic Benchmark NNUE"]
    notes = {
        634: "The c4 bishop pins f7. The queen pins g7 and protects h6. If 15…bxc4, then 16.Qxg7#.",
        635: "The push f5+ uncovers a rook check. The second queen guards the first as it delivers mate.",
        632: "White’s queen takes on d4, leaving f1 open for the rook. The knight on c4 covers b2.",
        637: "After checking on h2, the bishop steps to g3, opening the h-file for the queen and guarding f2.",
        652: "The e-pawn opens the queen’s diagonal. Taking the rook allows promotion with mate. The king runs into a pawn check instead.",
        639: "After 56…Kf2? 57.Rxd2+ Kg3 58.Rxg2+, White wins the rook. Instead, 56…Ke2! guards d1. The d-, b- and h-pawns all promote.",
        840: "After 27.Kh2, Black’s bishop guards g2 and h1. Promoting clears the queen’s diagonal. Only a knight on f1 checks the king.",
        684: "JEPAfish expected 9.O-O. Moving the knight instead leaves d1 undefended. The bishop on g4 prevents the king from taking the rook.",
    }
    for game in speed:
        game.update(note=notes[game["test"]], mark="*", elo=ratings[game["opponent"]])
    return gallery + """<section class="full best-gallery" id="speed-games">
    <h2>Best Games · Speed Chess</h2><p class="caption">Eight <a href="./?games=best&amp;event=speed">Speed Chess</a> wins by JEPAfish (2,558*). Records show wins, draws and losses. * All ratings here are provisional. The flexible 20 ms per move target is outside standard CCI time controls, so this scale fixes Stockfish 19 at its 2,400 setting (2,400*).</p>""" + "".join(panel(r) for r in speed) + "</section>"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    out = collect()
    puzzle = out.pop()
    path = ROOT / "home-puzzle.json"
    if cli.parse_args().check:
        assert puzzle == json.loads(path.read_bytes())
        assert out == json.loads(OUTPUT.read_bytes())
    else:
        path.write_text(json.dumps(puzzle,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
        OUTPUT.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n", encoding="utf-8",newline="\n")
    print("Verified",len(out),"JEPAfish wins from the archived PGNs.")
