"""Check the exported named channels with the standard native 712 evaluator."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from test_engine import chess, embed, np, score, unpack
from test_first import uci
from test_712 import BOARDS, ENGINE, NETWORK, Width712
from test_policy import run
from prepare import encode

NET = ROOT / "models/named/named712.nnue"
EXE = ROOT / "engine/jepa-named.exe"


def exact_test(boards, weights, slots):
    boards = list(BOARDS) + boards + [chess.Board("rnbqkbnr/pppppppp/8/8/8/Q7/1PPPPPPP/RNBQKBNR w KQkq - 0 1")]
    assert "default tuned var tuned var exact" in uci(["uci"], EXE)
    assert "ERROR" in uci(["setoption name Mode value plain"], EXE)
    limits = "go nodes 1300"
    ordinary = list(run(NET, "tuned", boards, limits, ENGINE))
    assert ordinary == list(run(NET, "tuned", boards, limits, EXE))
    errors = []
    for (b, _, row, _), (_, _, ref, _) in zip(run(NET, "exact", boards, limits, EXE), ordinary, strict=True):
        assert row["mode"] == "exact" and row["predictions"] == 0
        labels = np.array(encode(b)[1]).reshape(4, 2)
        np.testing.assert_allclose(row["current"], labels * np.array([40,100,100,100])[:, None], atol=.051)
        z = embed(b, weights, b.turn)
        z[slots] = (labels if b.turn else labels[:, ::-1]).ravel()
        neural, rules, total = row["blendCp"]
        errors.append(abs(neural-score(z, weights)[0]*(100 if b.turn else -100)))
        assert rules == ref["blendCp"][1] and total == int((neural+rules)/2)
    assert max(errors) < .505
    print("Matched",len(boards),"tuned search traces and exact scores. Maximum error",max(errors),"cp.")


def positions():
    # Rebuild the static inputs only. Castling flags and en passant are absent
    # from NNUE inputs, so these boards are not for reproducing game histories.
    for s in range(4):
        with np.load(ROOT / f"data/shard{s:03}.npz") as data:
            ids = data["valid"]
            slots = ids[np.linspace(0, len(ids)-1, 32, dtype=int)]
            for features, label in zip(data["x"][slots], data["y"][slots]):
                b = chess.Board(None)
                b.turn = not bool(label[9])
                for f in features:
                    if f != 768:
                        b.set_piece_at(int(f % 64), chess.Piece(int(f // 64 % 6) + 1, bool(f < 384)))
                assert b.is_valid()
                yield b


def main():
    report = json.loads(NET.with_suffix(".json").read_bytes())
    assert hashlib.sha256(NET.read_bytes()).hexdigest() == report["sha256"]
    weights = unpack(NET, NETWORK)
    slots = [i+j for i in range(252, 256) for j in (0, 356)]
    np.testing.assert_array_equal(weights[2][1:], np.eye(712)[slots])
    assert not weights[3][1:].any()
    for i, key in enumerate(("material", "space", "activity", "king_safety")):
        term = report["named_terms"][key]
        assert term["indices"] == slots[2*i:2*i+2]
        np.testing.assert_allclose(weights[2][0, term["indices"]]*100, term["cp_per_activation"])
    assert report["value_bias_cp"] == 100 * weights[3][0]
    Width712().check(NET)
    boards = list(positions())
    commands = [f"setoption name Model value {NET}", "setoption name Mode value tuned"]
    for b in boards:
        commands.extend(["position fen " + b.fen(), "eval", "go nodes 500", "ucinewgame"])
    output = uci(commands, ENGINE)
    assert "ERROR" not in output
    blocks = output.split("bestmove ")
    assert len(blocks) == len(boards)+1
    cp_errors, concept_errors = [], []
    for b, block in zip(boards, blocks):
        row = json.loads(block.split("info string jepa ")[1])
        assert row["predictions"] == 0
        z = embed(b, weights, b.turn)
        expected = z[slots].reshape(4, 2) * np.array([40,100,100,100])[:, None]
        if not b.turn:
            expected = expected[:, ::-1]
        concept_errors.append(abs(expected - row["current"]).max())
        value = score(z, weights)[0] * (100 if b.turn else -100)
        cp_errors.append(abs(value - row["blendCp"][0]))
    assert max(cp_errors) < .505 and max(concept_errors) < .051
    if EXE.exists():
        exact_test(boards, weights, slots)
    print("Passed 8 reference boards and", len(boards), "validation boards.",
          "Maximum errors", round(max(cp_errors), 5), "cp and", round(max(concept_errors), 5),
          "display units after native rounding.")


if __name__ == "__main__":
    main()
