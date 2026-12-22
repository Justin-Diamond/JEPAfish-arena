"""Reproduce the Main Arena game 875/21 feature with the native research builds."""
import chess.engine
from arasan_replay import (ROOT, WEB, POLICIES, EVAL, CONTROL, GREEDY, ORACLE,
                           sha, policy, replay, gzip, json, io, chess)

def run():
    pack = WEB / "arena384/875-2.bin"
    entry = json.loads(gzip.decompress(pack.read_bytes()))[0]
    assert (entry["testId"],entry["gameNumber"]) == (875,21)
    game = chess.pgn.read_game(io.StringIO(entry["pgn"]))
    boards = [game.board(), *(node.board() for node in game.mainline())]
    board = boards[34]
    assert board.san(boards[35].peek()) == "Ne4" and boards[-1].is_checkmate()
    assert sha(EVAL)==sha(GREEDY)==sha(ORACLE)==sha(WEB/"engine/JEPAfish-384.nnue")
    assert sha(EVAL.with_suffix(".nnue.pred"))==sha(WEB/"engine/JEPAfish-live.pred")
    report = entry["changes"][34][0][1]
    assert report["ply"]==34
    results = dict(match=875,game=21,ply=34,fen=board.fen(),archiveSha256=sha(pack),
                   recorded=report,continuation=board.variation_san(list(game.mainline_moves())[34:]),
                   policies={},freshCache={},stockfish19=[])
    for mode,(exe,weights) in POLICIES.items():
        results["policies"][mode]=policy(board,mode,ROOT/"engine"/exe,weights,"Ne4")
    for name,model,mode in (("live",EVAL,"super"),("fixed",EVAL,"fixed"),("supervised",CONTROL,"fixed")):
        _,r=replay(ROOT/"engine/super384.exe",model,mode,boards,{34:{}},[34],f'nodes {report["nodes"]}')
        del r["differsFromRecord"]
        results["freshCache"][name]=r
        print(name,r['move'],r['windowCp'],[(s["depth"],s["move"]) for s in r["trace"]],flush=True)
    with chess.engine.SimpleEngine.popen_uci(str(next((ROOT/".rivals/stockfish-sf_19").glob("*.exe")))) as engine:
        engine.configure({"Threads":1,"Hash":64})
        for r in engine.analyse(board,chess.engine.Limit(nodes=12000000),multipv=3):
            s=dict(cp=r["score"].white().score(),depth=r["depth"],pv=board.variation_san(r["pv"][:12]))
            print(s,flush=True)
            results["stockfish19"].append(s)
    (WEB/"study-data/leela-ne4.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")

if __name__=="__main__":
    run()
