"""Compare native policy output with independent full-sequence PyTorch inference."""
import hashlib
import json
import random
import subprocess

import chess
import chess.engine
import torch
import torch.nn.functional as F

from build import EXE, FILES, WEIGHTS, source


def read_weights():
    raw = WEIGHTS.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FILES["model.safetensors"]
    offset = 8 + int.from_bytes(raw[:8], "little")
    header = json.loads(raw[8:offset])
    del header["__metadata__"]
    result = {}
    for name, spec in header.items():
        start, stop = spec["data_offsets"]
        data = bytearray(raw[offset + start:offset + stop])
        result[name] = torch.frombuffer(data, dtype=torch.float32).reshape(spec["shape"])
    assert sum(w.numel() for w in result.values()) == 424_512
    return result


def reference(weights, ids):
    """Full causal attention, including every earlier output, as in the pinned model.py."""
    def linear(x, name):
        return F.linear(x, weights[name + ".weight"], weights[name + ".bias"])

    def norm(x, name):
        return F.layer_norm(x, (96,), weights[name + ".weight"], weights[name + ".bias"], 1e-5)

    batch, length = ids.shape
    x = weights["wte.weight"][ids] + weights["wpe.weight"][:length]
    mask = torch.ones(length, length, dtype=torch.bool).triu(1)
    for i in range(4):
        p = f"h.{i}."
        qkv = linear(norm(x, p + "ln_1"), p + "attn.c_attn")
        q, k, v = qkv.view(batch, length, 3, 4, 24).permute(2, 0, 3, 1, 4)
        logits = q @ k.transpose(-1, -2) / 24**0.5
        attention = logits.masked_fill(mask, -torch.inf).softmax(-1) @ v
        x = x + linear(attention.transpose(1, 2).reshape(batch, length, 96), p + "attn.c_proj")
        hidden = F.gelu(linear(norm(x, p + "ln_2"), p + "mlp.c_fc"))
        x = x + linear(hidden, p + "mlp.c_proj")
    return F.linear(norm(x, "ln_f"), weights["wte.weight"])


def encode(board, move, vocab):
    piece = board.piece_at(move.from_square)
    tokens = [("W" if piece.color else "B") + piece.symbol().upper(),
              chess.square_name(move.from_square) + "_f",
              chess.square_name(move.to_square) + "_t"]
    if move.promotion:
        tokens.append(chess.piece_symbol(move.promotion))
    return [vocab[t] for t in tokens]


def prompt(board, vocab):
    replay = board.root()
    plies = []
    for move in board.move_stack:
        plies.append(encode(replay, move, vocab))
        replay.push(move)
    while sum(map(len, plies)) > 380:
        del plies[:2]
    return [vocab["[BOS]"]] + [token for ply in plies for token in ply]


def positions():
    board = chess.Board()
    yield board.copy()
    for m in "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1".split():
        board.push_uci(m)
        if board.ply() in (1, 2, 5, 8, 9):
            yield board.copy()
    board = chess.Board()
    for m in "e2e4 a7a6 e4e5 d7d5".split():
        board.push_uci(m)
    yield board.copy()
    board.push_uci("e5d6")
    yield board
    board = chess.Board("7k/P7/8/8/8/8/7p/2K5 w - - 0 1")
    yield board.copy()
    board.push_uci("a7a8n")
    yield board
    # Exercise context shifts with legal, changing histories beyond the 384-token limit.
    board = chess.Board()
    rng = random.Random(612)
    for ply in range(1, 301):
        legal = sorted(board.legal_moves, key=lambda move: move.uci())
        board.push(rng.choice([m for m in legal if not board.is_capture(m) and not board.gives_check(m)] or legal))
        if ply in (125, 126, 127, 128, 300):
            yield board.copy()
    yield chess.Board()  # cache rewind


def uci_position(board):
    root = board.root()
    start = "startpos" if root == chess.Board() else "fen " + root.fen()
    moves = " ".join(m.uci() for m in board.move_stack)
    return "position " + start + (" moves " + moves if moves else "")


def verify():
    torch.set_num_threads(1)
    weights = read_weights()
    vocab = json.loads(source("vocab.json"))
    cases = list(positions())
    commands = ["uci", "isready"]
    for board in cases:
        commands.extend((uci_position(board), "go nodes 1000", "policy"))
    commands.extend(("position startpos moves f2f3 e7e5 g2g4 d8h4", "go depth 3", "quit"))
    run = subprocess.run([str(EXE)], input="\n".join(commands) + "\n", text=True,
                         capture_output=True, check=True, timeout=90)
    assert "id name ChessDux" in run.stdout and "readyok" in run.stdout
    assert "score cp" not in run.stdout and "score mate" not in run.stdout
    lines = iter(run.stdout.splitlines())
    max_logit = max_logp = 0
    count = 0
    for board in cases:
        fast = next(line.split()[1] for line in lines if line.startswith("bestmove "))
        ids = prompt(board, vocab)
        assert next(lines) == "tokens " + " ".join(map(str, ids))
        raw = next(lines).split()
        assert raw[0] == "logits"
        logits = torch.tensor(list(map(float, raw[1:])))
        truth = reference(weights, torch.tensor([ids]))[0, -1]
        max_logit = max(max_logit, (logits - truth).abs().max().item())
        native = {}
        for line in lines:
            if line.startswith("bestmove "):
                assert fast == line.split()[1]
                break
            if line.startswith("move "):
                _, name, score = line.split()
                native[name] = float(score)
        actual = {m.uci(): encode(board, m, vocab) for m in board.legal_moves}
        assert native.keys() == actual.keys()
        # Independently score every candidate without prefix caching or pruning.
        expected = {}
        for length in (3, 4):
            group = [m for m in actual if len(actual[m]) == length]
            for i in range(0, len(group), 4):
                batch = group[i:i+4]
                x = torch.tensor([ids + actual[m][:-1] for m in batch])
                lp = reference(weights, x)[:, -length:, :].double().log_softmax(-1)
                for n, m in enumerate(batch):
                    expected[m] = sum(lp[n, j, token].item() for j, token in enumerate(actual[m]))
                    max_logp = max(max_logp, abs(expected[m] - native[m]))
        assert fast == min(expected, key=lambda m: (-expected[m], m)), (board.fen(), fast)
        count += len(expected)
    assert next(line for line in lines if line.startswith("bestmove ")) == "bestmove 0000"
    print(f"{len(cases)} positions, {count} legal scores, {max_logit=:.3g}, {max_logp=:.3g}")
    assert max_logit < 0.001 and max_logp < 0.002

    with chess.engine.SimpleEngine.popen_uci(str(EXE)) as engine:
        assert engine.id["name"] == "ChessDux" and engine.options["EvalFile"].default == "chessgpt.bin"
        board = chess.Board()
        for name in ("e2e4", "e7e5", "g1f3", "b8c6"):
            reply = engine.play(board, chess.engine.Limit(time=0.05), info=chess.engine.INFO_ALL)
            assert reply.move == board.parse_uci(name) and reply.info["pv"] == [reply.move]
            assert "time" in reply.info and "score" not in reply.info
            board.push(reply.move)
        engine.quit()
    print("UCI, legal masking, history, cache, rolling context and terminal handling passed.")


if __name__ == "__main__":
    verify()
