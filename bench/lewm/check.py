"""Compare UCI output with the pinned Space's get_model_move on the same model."""
import ast
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import adapter
import chess


def main():
    app = adapter.verified("app.py", "02da97d767faf44b65cab12efc5c35477e8eb6fd1fa0d0ecd036d8d1be2ffafe")
    # Extract only the reviewed FEN-to-move function. No Gradio server or upstream loader.
    fn, = [node for node in ast.parse(app).body
           if isinstance(node, ast.FunctionDef) and node.name == "get_model_move"]
    model = adapter.load()
    context = {"chess": chess, "model": model, "T": adapter.upstream}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "app.py", "exec"), context)
    reference = context["get_model_move"]
    boards = [chess.Board(), chess.Board("k7/4P3/8/8/8/8/8/7K w - - 0 1"),
              chess.Board("7K/8/8/8/8/8/4p3/k7 b - - 0 1"),
              chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"),
              chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")]
    moves = ["e2e4", "c7c5", "g1f3", "b8c6"]
    for i in range(1, len(moves) + 1):
        board = chess.Board()
        for move in moves[:i]:
            board.push_uci(move)
        boards.append(board)
    for line in Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines():
        if not line or line.startswith("#"):
            continue
        board = chess.Board()
        for san in line.split("|")[1].split():
            board.push_san(san)
        boards.append(board)
    commands = ["uci", "isready"]
    expected = []
    for i, board in enumerate(boards):
        position = "position fen " + board.fen()
        if board.move_stack and i % 2:
            position = "position startpos moves " + " ".join(m.uci() for m in board.move_stack)
        commands.extend(["ucinewgame", position, "go movetime 20"])
        expected.append(reference(board.fen())["move"] or "0000")
    commands.append("quit")
    stdin, load = sys.stdin, adapter.load
    out = StringIO()
    try:
        sys.stdin = StringIO("\n".join(commands) + "\n")
        adapter.load = lambda: model
        with redirect_stdout(out):
            adapter.main()
    finally:
        sys.stdin, adapter.load = stdin, load
    actual = [s.split()[1] for s in out.getvalue().splitlines() if s.startswith("bestmove ")]
    if expected != actual:
        raise AssertionError((expected, actual))
    params = {k: sum(p.numel() for p in mod.parameters()) for k, mod in model.named_children()}
    print(json.dumps({"positions": len(boards), "matching": len(actual), "examples": actual[:9],
                      "parameters": sum(params.values()), "byComponent": params,
                      "usedByPolicy": sum(params[k] for k in ("encoder", "enc_proj", "policy_head"))}))


if __name__ == "__main__":
    main()
