"""Replay earlier policy decisions against the two local CPU exports.

Read only. Requires the original OpenBench replay files and prepared CPU
adapters. Use all LeWM moves and the first Antix5 decision in every game.
"""
import io
import json
import sys

from ltc_rivals_extra import ROOT, HOST, PYTHON, RIVALS, HASHES, check

sys.path.insert(0, str(RIVALS / "chessjepa-antix5/runtime"))
import ltc_rivals_cpu as cpu
import chess.pgn


def replay(match, name, policy, first_only):
    rel = PYTHON[name]
    if (RIVALS / (rel + ".py")).read_bytes() != HOST.read_bytes():
        raise RuntimeError(f"Stale CPU host for {name}")
    check(RIVALS / (rel + ".bin"), HASHES[rel + ".bin"])
    model = cpu.load(RIVALS / (rel + ".bin"))
    games = decisions = 0
    differences = []
    for number in range(1, 101):
        path = ROOT / "runs/replays" / f"{match}-{number}.json"
        game = chess.pgn.read_game(io.StringIO(json.loads(path.read_bytes())["pgn"]))
        if game.errors or name not in (game.headers["White"], game.headers["Black"]):
            raise RuntimeError(f"Wrong game in {path.name}")
        board = game.board()
        compared = False
        for node in game.mainline():
            # In the historical PGN only engine-selected moves carry telemetry.
            side = "White" if board.turn else "Black"
            if node.comments and game.headers[side] == name:
                selected, _ = policy(model, board)
                compared = True
                decisions += 1
                if selected != node.move.uci():
                    differences.append((number, board.ply(), node.move.uci(), selected))
                if first_only:
                    break
            board.push(node.move)
        games += int(compared)
    print(f"{name} match {match}, {games} games, {decisions} decisions, {len(differences)} differences",
          flush=True)
    if games != 100 or differences:
        raise RuntimeError(f"Unexpected policy output for {name}: {differences[:10]}")


if __name__ == "__main__":
    replay(684, "LeWM-Chess", cpu.lewm, first_only=False)
    replay(665, "ChessJEPA Difference", cpu.chessjepa, first_only=True)
