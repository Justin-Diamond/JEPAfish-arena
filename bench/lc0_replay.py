"""Verify OpenBench 654, game 6, before Black's ninth move.

Run python -B bench/lc0_replay.py with the native builds and weights described
in arasan_replay.py and Stockfish 19. Use --publish to refresh the study data.
The node limit here comes from the recorded search, not a new timed game.
"""
import argparse
import gzip
import io
import json
from pathlib import Path

import chess.engine
import chess.pgn

from arasan_replay import (CONTROL, EVAL, POLICIES, ROOT, WEB, policy, replay, sha)

PACK = WEB / "arena384/654-0.bin"
RESULT = WEB / "study-data/lc0-replay.json"
PLY = 17


def reference():
    rows = json.loads(gzip.decompress(PACK.read_bytes()))
    entry = next(row for row in rows if (row["testId"], row["gameNumber"]) == (654, 6))
    game = chess.pgn.read_game(io.StringIO(entry["pgn"]))
    boards = [game.board(), *(node.board() for node in game.mainline())]
    recorded = {}
    for ply, changes in enumerate(entry["changes"][:PLY+1]):
        for side, info in changes:
            if side == 1 and info["ply"] == ply:
                # Arena evaluations are White-relative. UCI scores are for the mover.
                move = boards[ply].san(boards[ply+1].peek())
                recorded[ply] = dict(move=move, cp=round(-info["eval"]*100), **{
                    k: info[k] for k in ("depth", "nodes", "pv", "windowCp", "retries")})
    if (game.errors or game.headers["Result"] != "0-1" or not boards[-1].is_checkmate()
            or list(recorded) != [11, 13, 15, 17] or recorded[PLY]["move"] != "g5"):
        raise ValueError("Unexpected game record")
    return boards, recorded


def judge(board, exe):
    lines = []
    with chess.engine.SimpleEngine.popen_uci(exe) as sf:
        if sf.id["name"] != "Stockfish 19":
            raise ValueError("Use Stockfish 19 to reproduce the independent analysis")
        sf.configure({"Threads": 1, "Hash": 16, "UCI_LimitStrength": False, "Skill Level": 20})
        for move in (None, "g5", "O-O", "Nxe4", "c5"):
            roots = [board.parse_san(move)] if move else None
            info = sf.analyse(board, chess.engine.Limit(nodes=500_000), game=object(), root_moves=roots)
            lines.append(dict(root=move or "unrestricted", cp=info["score"].black().score(),
                              depth=info["depth"], nodes=info["nodes"], pv=board.variation_san(info["pv"][:8])))
    return lines


def experiment(engine, stockfish):
    boards, recorded = reference()
    files = [PACK, engine, EVAL, EVAL.with_suffix(".nnue.pred"), CONTROL, stockfish]
    if sha(EVAL) != sha(WEB / "engine/JEPAfish-384.nnue"):
        raise ValueError("Evaluator does not match the released weights")
    if sha(EVAL.with_suffix(".nnue.pred")) != sha(WEB / "engine/JEPAfish-live.pred"):
        raise ValueError("Predictor does not match the released weights")
    policies = {}
    for mode, (exe, model) in POLICIES.items():
        if sha(model) != sha(EVAL):
            raise ValueError("Different evaluator in searchless policy")
        if mode == "multioracle":
            pred = model.with_suffix(".nnue.pred")
            if sha(pred) != sha(WEB / "engine/JEPAfish-oracle.pred"):
                raise ValueError("Oracle predictor does not match the released weights")
            files.append(pred)
        files.append(engine.parent / exe)
        result = policy(boards[PLY], mode, engine.parent / exe, model, target="g5")
        del result["scoresCp"]
        policies[mode] = result

    cap = recorded[PLY]["nodes"]
    comparisons = []
    for model, mode in ((EVAL, "super"), (EVAL, "fixed"), (CONTROL, "fixed"),
                        (EVAL, "tuned"), (CONTROL, "tuned")):
        row = dict(evaluator=model.name, mode=mode)
        for state, plies in (("replayed", list(recorded)), ("fresh", [PLY])):
            prefix, limited = replay(engine, model, mode, boards, recorded, plies, f"nodes {cap}")
            history, depth = replay(engine, model, mode, boards, recorded, plies, "depth 5")
            if prefix != history or limited["trace"][:5] != depth["trace"][:limited["depth"]]:
                raise ValueError("The two replay limits disagree on a completed iteration")
            if state == "replayed" and mode == "super":
                if any(s["differsFromRecord"] for s in prefix+[limited]):
                    raise ValueError("Could not reproduce the recorded searches")
            row[state] = dict(atNodeCap=limited["move"], completedDepth=limited["depth"],
                              windowCp=limited["windowCp"], previousChoices=[s["move"] for s in prefix],
                              throughDepth5=[[s["depth"], s["move"], s["cp"], s["nodes"]]
                                             for s in depth["trace"]])
        comparisons.append(row)
    return {
        "source": "https://justin-diamond.github.io/JEPAfish/?test=654&game=6&ply=17",
        "selection": "Illustration selected after screening Arena wins for divergent choices. "
                     "It cannot estimate how often either evaluator finds better moves.",
        "fen": boards[PLY].fen(), "ply": PLY, "hashMiB": 16, "threads": 1,
        "game": boards[0].variation_san(boards[-1].move_stack), "result": "0-1",
        "recordedBlack": [dict(ply=ply, **data) for ply, data in recorded.items()],
        "units": "All scores in centipawns for Black. throughDepth5 lists depth, move, score, cumulative nodes.",
        "method": "Independent node cap and depth 5 runs. Fresh starts at ply 17. Replayed retains search "
                  "state across Black's three earlier node budgets, always following the actual moves. "
                  "super uses live window selection, fixed uses ±40 cp, tuned uses full bounds.",
        "nodeCap": cap, "comparisons": comparisons, "policies": policies,
        "judge": "Stockfish 19 at full strength. Fresh hash and a 500,000-node target per line. "
                 "The first line is unrestricted. Others force only the first move.",
        "stockfish19": judge(boards[PLY], stockfish),
        "sha256": {p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else p.name: sha(p) for p in files},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "engine/super384.exe")
    parser.add_argument("--stockfish", type=Path,
                        default=ROOT / ".rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    data = experiment(args.engine.resolve(), args.stockfish.resolve())
    for row in data["comparisons"]:
        print(row["evaluator"], row["mode"], row["replayed"]["atNodeCap"], row["fresh"]["atNodeCap"])
    if args.publish:
        RESULT.write_text(json.dumps(data, ensure_ascii=False, indent=1)+"\n", encoding="utf8", newline="\n")
    if data != json.loads(RESULT.read_bytes()):
        raise SystemExit("Published evidence or file hashes differ from the replay")
