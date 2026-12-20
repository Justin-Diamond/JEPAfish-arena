"""Replay the decision after 14...b5 in OpenBench 634, game 37.

Run python -B bench/arasan_replay.py to verify the published evidence or
append --publish to refresh it. Requires python-chess and the native research
engines built by engine/{super,searchless,oracle}384.py. Oracle expects
public/engine/{JEPAfish-384.nnue,JEPAfish-oracle.pred} as
models/oracle384/{live.nnue,live.nnue.pred}. No games or database writes.
"""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess

import chess.pgn

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "public"
PACK = WEB / "arena384/634-3.bin"
RESULT = WEB / "study-data/arasan-replay.json"
EVAL = ROOT / "models/super384/live.nnue"
CONTROL = WEB / "engine/Benchmark-384.nnue"
GREEDY = ROOT / "models/dozen-million/dozen.nnue"
ORACLE = ROOT / "models/oracle384/live.nnue"
POLICIES = {"greedy": ("searchless384.exe", GREEDY), "multioracle": ("oracle384.exe", ORACLE)}
PLY = 28


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reference():
    pack = json.loads(gzip.decompress(PACK.read_bytes()))
    entry = next(g for g in pack if (g["testId"], g["gameNumber"]) == (634, 37))
    game = chess.pgn.read_game(io.StringIO(entry["pgn"]))
    if game.errors:
        raise ValueError(game.errors)
    boards = [game.board(), *(node.board() for node in game.mainline())]
    rows = {}
    for ply, changes in enumerate(entry["changes"][:PLY+1]):
        for side, info in changes:
            if side == 0 and info["ply"] == ply:
                move = boards[ply].san(boards[ply+1].peek())
                rows[ply] = dict(move=move, cp=round(info["eval"]*100), **{
                    k: info[k] for k in ("depth", "nodes", "pv", "windowCp", "retries")})
    if list(rows) != list(range(12, PLY+1, 2)) or rows[PLY]["move"] != "Qg6":
        raise ValueError("Unexpected recorded history")
    return boards, rows


def parse_search(board, lines, mode):
    depths = {}
    for line in lines:
        if line.startswith("info depth "):
            fields = line.split()
            d = int(fields[2])
            pv = [chess.Move.from_uci(m) for m in fields[fields.index("pv")+1:]]
            move = board.san(pv[0])
            nodes = int(fields[fields.index("nodes")+1])
            # On a hard stop the final info repeats the last completed depth
            # with total work including the incomplete next iteration.
            depths.setdefault(d, dict(depth=d, nodes=nodes, cp=int(fields[fields.index("cp")+1]),
                                      move=move, pv=board.variation_san(pv)))
        elif line.startswith("info string jepa "):
            meta = json.loads(line.removeprefix("info string jepa "))
        elif line.startswith("bestmove "):
            if board.parse_uci(line.split()[1]) != pv[0] or meta["mode"] != mode:
                raise ValueError("Unexpected search mode or best move")
            return dict(depths[d], nodes=nodes, windowCp=meta["windowCp"], retries=meta["retries"],
                        trace=list(depths.values()))
    raise ValueError("Missing UCI result")


def replay(engine, model, mode, boards, recorded, plies, limit):
    # Each run starts a new process. A position command joins the previous
    # search without clearing its cache, and this engine joins the last at EOF.
    commands = ["uci", "setoption name Hash value 16", f"setoption name Model value {model}",
                f"setoption name Mode value {mode}", "ucinewgame"]
    for ply in plies:
        commands.append("position startpos moves " + " ".join(m.uci() for m in boards[ply].move_stack))
        commands.append("go " + (limit if ply == plies[-1] else f"nodes {recorded[ply]['nodes']}"))
    run = subprocess.run([engine], text=True, input="\n".join(commands)+"\n", capture_output=True,
                         check=True, timeout=60)
    if "ERROR" in run.stdout:
        raise ValueError(run.stdout)
    lines = iter(run.stdout.splitlines())
    results = []
    for ply in plies:
        row = parse_search(boards[ply], lines, mode)
        row["ply"] = ply
        row["differsFromRecord"] = [k for k, v in recorded[ply].items() if row[k] != v]
        if ply != plies[-1]:
            del row["trace"]
        results.append(row)
    return results[:-1], results[-1]


def policy(board, mode, exe, model, target="Qg6"):
    # Both policies score the legal moves once. The 20 ms request serves only
    # to verify that normal UCI play selects the same move as inspect.
    commands = [f"setoption name Model value {model}", f"setoption name Mode value {mode}",
                "position fen " + board.fen(), "inspect", "go movetime 20", "quit"]
    run = subprocess.run([exe], text=True, input="\n".join(commands)+"\n", capture_output=True,
                         check=True, timeout=20)
    scores, choices, reports = {}, [], []
    for line in run.stdout.splitlines():
        if line.startswith("candidate "):
            _, move, cp, *_ = line.split()
            scores[board.san(board.parse_uci(move))] = int(cp)
        elif line.startswith("bestmove "):
            choices.append(board.san(board.parse_uci(line.split()[1])))
        elif line.startswith("info string jepa "):
            reports.append(json.loads(line.removeprefix("info string jepa ")))
    inspect, play = reports
    if (inspect != play or play["mode"] != mode or choices[0] != choices[1] or
            len(scores) != board.legal_moves.count() or scores[choices[0]] != max(scores.values())):
        raise ValueError("Policy inspection disagrees with normal play")
    q = scores[target]
    ahead = sum(v > q for v in scores.values())
    result = dict(move=choices[0], cp=scores[choices[0]], candidates=len(scores),
                  predictions=play["predictions"], horizons=play.get("horizons", []))
    result[target.lower()] = dict(rank=ahead+1, cp=q, ahead=ahead,
                                  tiedMoves=sorted(m for m, v in scores.items() if v == q))
    result["scoresCp"] = dict(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])))
    return result


def experiment(engine):
    if (sha(EVAL) != sha(WEB / "engine/JEPAfish-384.nnue") or
            sha(EVAL.with_suffix(".nnue.pred")) != sha(WEB / "engine/JEPAfish-live.pred")):
        raise ValueError("Local JEPAfish weights differ from the public weights")
    if not sha(EVAL) == sha(GREEDY) == sha(ORACLE):
        raise ValueError("The policies require identical evaluators")
    if sha(ORACLE.with_suffix(".nnue.pred")) != sha(WEB / "engine/JEPAfish-oracle.pred"):
        raise ValueError("Oracle predictor differs from public weights")
    boards, recorded = reference()
    files = [engine, PACK, EVAL, EVAL.with_suffix(".nnue.pred"), CONTROL, GREEDY,
             ORACLE, ORACLE.with_suffix(".nnue.pred")]
    policies = {}
    for mode, (name, model) in POLICIES.items():
        binary = engine.parent / name
        files.append(binary)
        policies[mode] = policy(boards[PLY], mode, binary, model)
    rows, setup = [], []
    for name, model, mode in (("JEPAfish", EVAL, "super"), ("JEPAfish fixed", EVAL, "fixed"),
                              ("Supervised 384 fixed", CONTROL, "fixed"), ("JEPAfish full", EVAL, "tuned")):
        result = dict(name=name, mode=mode, evaluator=model.name)
        # Start each move-13 comparison with an empty cache. This removes
        # earlier search decisions as a possible explanation for Qc2 vs Re1.
        trial = dict(name=name)
        for budget in (f"nodes {recorded[24]['nodes']}", "depth 6"):
            _, trial[budget] = replay(engine, model, mode, boards, recorded, [24], budget)
        setup.append(trial)
        for state, plies in (("fresh", [PLY]), ("replayed", list(recorded))):
            runs = result[state] = {}
            for budget in ("nodes", "depth"):
                limit = f"{budget} {recorded[PLY][budget]}"
                prefix, runs[budget] = replay(engine, model, mode, boards, recorded, plies, limit)
                if state == "replayed" and result.setdefault("priorWhiteSearches", prefix) != prefix:
                    raise ValueError("History was not reproduced deterministically")
        rows.append(result)
    return {
        "source": "https://justin-diamond.github.io/JEPAfish/?test=634&game=37&ply=28",
        "fen": boards[PLY].fen(), "ply": PLY, "hashMiB": 16, "threads": 1,
        "sha256": {f.relative_to(ROOT).as_posix() if f.is_relative_to(ROOT) else f.name: sha(f) for f in files},
        "method": "Independent 17,247-node and depth-seven runs. Fresh starts with zero search history. "
                  "Replayed retains cache, move history and killers across White's eight previous searches "
                  "at recorded node limits, always advancing along the actual game even after a different choice.",
        "units": "White cp. Nodes in trace are cumulative through each completed depth. Final nodes include "
                 "unfinished work. windowCp is the half-width from depth four. Zero indicates full bounds.",
        "recordedWhite": [dict(ply=ply, **data) for ply, data in recorded.items()],
        "move13": {"fen": boards[24].fen(), "ply": 24, "fresh": setup},
        "results": rows,
        "policyMethod": "Inspect and go movetime 20 agree. Ranks are 1 + count strictly ahead. "
                        "tiedMoves includes Qg6. Each Oracle horizon starts after the candidate move.",
        "policies": policies,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "engine/super384.exe")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    evidence = experiment(args.engine.resolve())
    for row in evidence["results"]:
        print(row["name"], row["replayed"]["nodes"]["move"], "depth 7 nodes",
              *(row[k]["depth"]["nodes"] for k in ("fresh", "replayed")))
    if args.publish:
        RESULT.write_text(json.dumps(evidence, indent=2)+"\n", encoding="utf8", newline="\n")
    if evidence != json.loads(RESULT.read_bytes()):
        raise SystemExit("Published data or file hashes differ from the replay.")
