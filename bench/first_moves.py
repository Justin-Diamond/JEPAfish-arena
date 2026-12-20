"""Measure the move effect of root forecasts, keeping the evaluator and budget fixed."""
from contextlib import ExitStack
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import chess
from influence import positions
from speed import ROOT, digest, search, start

NODES = 8000
MODES = ("tuned", "foresight")
OUT = ROOT / "runs/first"


def test(name, board_list):
    exe = ROOT / f"engine/{name}.exe"
    model = ROOT / f"models/{name}.nnue"
    examples = []
    with ExitStack() as stack:
        # The original standalone binary needs weights next to it at startup.
        folder = Path(stack.enter_context(TemporaryDirectory()))
        for source in (exe, model, Path(str(model) + ".pred")):
            copyfile(source, folder / source.name)
        exe = folder / exe.name
        players = {mode: start(stack, exe, model, mode, 16) for mode in MODES}
        for label, board in board_list:
            row = {"opening": label, "fen": board.fen()}
            for mode, player in players.items():
                state = search(player, board, NODES, mode, with_report=True)
                report = state["report"]
                expected = board.legal_moves.count() if mode == "foresight" else 0
                assert report["predictions"] == expected and 0 < state["nodes"] <= NODES
                move = chess.Move.from_uci(state["bestmove"])
                row[mode] = dict(san=board.san(move), score=state["score"], depth=state["depth"],
                                 nodes=state["nodes"], pv=state["pv"], report=report)
            examples.append(row)
    changed = sum(row["tuned"]["san"] != row["foresight"]["san"] for row in examples)
    return dict(positions=len(examples), changed=changed, model_sha256=digest(model),
                binary_sha256=digest(ROOT / "engine" / exe.name), examples=examples)


def ablate(board_list, reference, remove_value=False):
    """Erase exactly one output group in a temporary v1 network after training."""
    model = ROOT / "models/JEPAfish-v1.nnue"
    data = bytearray(model.read_bytes())
    assert len(data) == 201481 * 4
    for k in ([0] if remove_value else range(1, 9)):
        offset = 4 * (196864 + k * 512)
        data[offset:offset + 2048] = bytes(2048)
        offset = 4 * (201472 + k)
        data[offset:offset + 4] = bytes(4)
    changed = {k: [] for k in ("move", "score", "pv", "depth", "bias", "delta")}
    with ExitStack() as stack:
        folder = Path(stack.enter_context(TemporaryDirectory()))
        exe = folder / "JEPAfish-v1.exe"
        copyfile(ROOT / "engine" / exe.name, exe)
        copyfile(Path(str(model) + ".pred"), folder / (model.name + ".pred"))
        local = folder / model.name
        local.write_bytes(data)
        player = start(stack, exe, local, "foresight", 16)
        for (label, board), original in zip(board_list, reference["examples"], strict=True):
            assert original["fen"] == board.fen()
            state = search(player, board, NODES, "foresight", with_report=True)
            old = original["foresight"]
            before, after = old["report"], state["report"]
            if remove_value:
                assert after["forecastDeltaCp"] == after["forecastBiasCp"] == 0
                assert before["current"] == after["current"] and before["forecast"] == after["forecast"]
            else:
                assert after["current"] == after["forecast"] == [[0, 0]] * 4
            checks = dict(move=old["san"] != board.san(chess.Move.from_uci(state["bestmove"])),
                          score=old["score"] != state["score"], pv=old["pv"] != state["pv"],
                          depth=old["depth"] != state["depth"],
                          bias=before["forecastBiasCp"] != after["forecastBiasCp"],
                          delta=before["forecastDeltaCp"] != after["forecastDeltaCp"])
            for key, difference in checks.items():
                if difference:
                    changed[key].append(label)
    return dict(positions=len(board_list), changed={k: len(v) for k, v in changed.items()},
                changed_move_openings=changed["move"])


if __name__ == "__main__":
    boards = list(positions())
    results = {"nodes": NODES, "hash_mb": 16, "book": "bench/combined.txt"}
    for name in ("JEPAfish-v1", "JEPA-first"):
        results[name] = test(name, boards)
        print(name, results[name]["changed"], "choices changed in", len(boards), "positions", flush=True)
    for label, flag in (("concepts_zero", False), ("value_zero", True)):
        results[label] = ablate(boards, results["JEPAfish-v1"], flag)
        print(label, results[label]["changed"], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "moves.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
