"""Measure move-level effects of training, root ordering and score correction."""

import argparse
import json
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import chess
from speed import ROOT, digest, read, send, start

BOOK = ROOT / "bench/combined.txt"
ARENA = ROOT / "models/arena.nnue"
PRED = Path(str(ARENA) + ".pred")
BASE = ROOT / "models/hq-baseline.nnue"
NODES = 8000
HASH = 16
SEARCH_FIELDS = ("move", "score", "depth", "nodes", "pv")
COMPARISONS = (
    ("Training", "baseline", "tuned"),
    ("Use forecast for ordering", "tuned", "guided"),
    ("Use forecast for scoring", "tuned", "foresight"),
    ("Learned ordering vs identity", "guided_identity", "guided"),
    ("Learned scoring vs identity", "foresight_identity", "foresight"),
    ("Ordering vs scoring", "guided", "foresight"),
    ("Ordering using child value only", "tuned", "guided_identity"),
    ("Tuned predictor control", "tuned_identity", "tuned"),
    ("Zero correction control", "tuned", "foresight_identity"),
)


def positions():
    seen = set()
    for line in BOOK.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        label, moves = line.split("|", 1)
        b = chess.Board()
        for move in moves.split():
            b.push_san(move)
        key = tuple(b.fen().split()[:4])
        if key in seen or not b.is_valid() or b.is_game_over():
            raise ValueError(f"Bad opening {label}")
        seen.add(key)
        yield label.strip(), b
    if len(seen) != 300:
        raise ValueError("Expected 300 unique legal openings")


def query(proc, board, mode, identity):
    send(proc, "ucinewgame")
    if board.move_stack:
        send(proc, "position startpos moves " + " ".join(m.uci() for m in board.move_stack))
    else:
        send(proc, "position fen " + board.fen())
    send(proc, "isready")
    if read(proc) != "readyok":
        raise RuntimeError("UCI engine not ready")
    send(proc, f"go nodes {NODES}")
    info = meta = None
    while True:
        line = read(proc)
        if line.startswith("bestmove "):
            best = chess.Move.from_uci(line.split()[1])
            break
        if line.startswith("info depth "):
            info = line.split()
        if line.startswith("info string jepa "):
            meta = json.loads(line.removeprefix("info string jepa "))
    if not info or not meta or meta["mode"] != mode or best not in board.legal_moves:
        raise RuntimeError(f"Invalid {mode} search at {board.fen()}")
    predictions = board.legal_moves.count() if mode in ("guided", "foresight") else 0
    if meta["predictions"] != predictions:
        raise RuntimeError("Unexpected number of root forecasts")
    if identity and meta.get("forecast") != meta["current"]:
        raise RuntimeError("Zero predictor did not copy the current embedding")
    if mode == "foresight":
        if abs(meta["forecastBiasCp"]) > 16:
            raise RuntimeError("Out-of-range root bonus")
        if identity and (meta["forecastDeltaCp"] or meta["forecastBiasCp"]):
            raise RuntimeError("Identity predictor produced a root correction")
    score = info.index("score") + 1
    nodes = int(info[info.index("nodes") + 1])
    if not 0 < nodes <= NODES:
        raise RuntimeError("Search exceeded the node budget")
    return {
        "move": best.uci(),
        "san": board.san(best),
        "score": " ".join(info[score : score + 2]),
        "depth": int(info[info.index("depth") + 1]),
        "nodes": nodes,
        "pv": info[info.index("pv") + 1 :],
        "predictions": predictions,
        **{
            k: meta[k]
            for k in ("current", "forecast", "forecastDeltaCp", "forecastBiasCp")
            if k in meta
        },
    }


def compare(rows, name, left, right):
    diff = {
        key: sum(row[left][key] != row[right][key] for row in rows)
        for key in SEARCH_FIELDS
    }
    changed = [
        row["opening"] for row in rows if row[left]["move"] != row[right]["move"]
    ]
    return {
        "name": name,
        "from": left,
        "to": right,
        "changed": diff,
        "move_change_rate": len(changed) / len(rows),
        "openings": changed,
    }


def render(result):
    rows = result["positions"]
    lines = [
        "# Does JEPA change which move gets played?",
        "",
        (
            "Each row compares two searches of the same 300 openings. Every search starts a new game "
            "with an empty 16 MiB hash, one thread, and an 8,000-node cap. Positions follow the file "
            "order in bench/combined.txt and include move history. Changes measure influence on this "
            "sample. They do not establish which move is better."
        ),
        "",
        "| Comparison | From | To | Move changes | Rate | Score changes | Depth changes | PV changes |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for item in result["comparisons"]:
        c = item["changed"]
        lines.append(
            f"| {item['name']} | {item['from']} | {item['to']} | {c['move']} | "
            f"{item['move_change_rate']:.1%} | {c['score']} | {c['depth']} | {c['pv']} |"
        )
    lines.extend(
        [
            "",
            "## Reading the comparisons",
            "",
            (
                "Baseline uses hq-baseline.nnue in tuned search. All other variants use the same arena.nnue "
                "evaluator. Both training runs used the same data, seed and matched masking random draws. "
                "Their differences reflect the training intervention on this run, with no predictor calls "
                "used in tuned move selection."
            ),
            "",
            (
                "Guided orders root moves by predicted future value. Foresight instead applies a bounded "
                "correction to the root score from the change between the child value and its four-ply "
                "forecast. The correction divides this change by 12, truncates toward zero and caps "
                "the result at ±16 centipawns. The scoring and ordering arms each forecast once per legal root move."
            ),
            "",
            (
                "The identity controls replace the predictor with 66,112 zero weights in a temporary copy. "
                "The residual predictor then copies its input. This leaves the ordinary child value available "
                "for ordering and gives exactly zero score correction. We checked the copied concept readings, "
                "zero correction, and equality of move, PV, score, depth and node count between tuned searches "
                "and the identity scoring control on all 300 positions."
            ),
            "",
            "## First changed moves in book order",
            "",
            (
                "The first three differing boards per comparison appear below. The last column shows the "
                "learned foresight correction on its chosen move in White-perspective centipawns. Changes to "
                "the scores of other candidates can affect the choice even when this number is zero."
            ),
        ]
    )
    for item in result["comparisons"]:
        if not item["openings"]:
            continue
        a, b = item["from"], item["to"]
        lines.extend(
            [
                "",
                f"### {item['name']}",
                "",
                f"| Opening | FEN | {a} | {b} | Foresight correction |",
                "|---|---|---|---|---:|",
            ]
        )
        for row in rows:
            if row["opening"] in item["openings"][:3]:
                bias = (
                    f"{row['foresight']['forecastBiasCp']:+d}"
                    if "foresight" in (a, b)
                    else "—"
                )
                lines.append(
                    f"| {row['opening']} | `{row['fen']}` | {row[a]['san']} | {row[b]['san']} | {bias} |"
                )
    lines += [
        "",
        (
            "All 300 boards, recommendations, search scores in side-to-move units, principal "
            "variations, and engine and model hashes are in runs/influence.json."
        ),
    ]
    return "\n".join(lines) + "\n"


def run(exe):
    if not exe.is_file():
        raise FileNotFoundError(exe)
    expected = 66112 * 4
    if PRED.stat().st_size != expected or not any(PRED.read_bytes()):
        raise ValueError("Expected a trained 66,112-parameter predictor")
    hashes = {p.name: digest(p) for p in (exe, ARENA, BASE, PRED, BOOK)}
    rows = []
    with TemporaryDirectory() as dirname, ExitStack() as stack:
        copy = Path(dirname) / ARENA.name
        shutil.copyfile(ARENA, copy)
        zero = Path(str(copy) + ".pred")
        zero.write_bytes(bytes(expected))
        if digest(copy) != digest(ARENA) or any(zero.read_bytes()):
            raise RuntimeError("Identity control setup failed")
        variants = {"baseline": (BASE, "tuned")}
        for mode in ("tuned", "guided", "foresight"):
            variants[mode] = ARENA, mode
            variants[mode + "_identity"] = copy, mode
        players = {
            key: start(stack, exe, model, mode, HASH)
            for key, (model, mode) in variants.items()
        }
        for name, board in positions():
            row = {
                "opening": name,
                "fen": board.fen(),
                "legal_moves": board.legal_moves.count(),
            }
            row["line"] = chess.Board().variation_san(board.move_stack)
            for key, (model, mode) in variants.items():
                row[key] = query(players[key], board, mode, model == copy)
                if model != BASE and row[key]["current"] != row["tuned"]["current"]:
                    raise RuntimeError("Evaluator changed across search modes")
            for control in ("tuned_identity", "foresight_identity"):
                if any(row["tuned"][k] != row[control][k] for k in SEARCH_FIELDS):
                    raise RuntimeError(f"Unexpected {control} mismatch at {name}")
            rows.append(row)
        zero_hash = digest(zero)
    if hashes != {p.name: digest(p) for p in (exe, ARENA, BASE, PRED, BOOK)}:
        raise RuntimeError("Input changed during experiment")
    out = {
        "sha256": hashes,
        "identity_sha256": zero_hash,
        "node_limit": NODES,
        "hash_mib": HASH,
        "positions": rows,
        "comparisons": [compare(rows, *c) for c in COMPARISONS],
        "selected_nonzero_bias": sum(
            row["foresight"]["forecastBiasCp"] != 0 for row in rows
        ),
        "predictions_per_predictive_arm": sum(row["legal_moves"] for row in rows),
    }
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs/influence.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "INFLUENCE.md").write_text(render(out), encoding="utf-8")
    for item in out["comparisons"]:
        print(item["name"], item["changed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "engine/jepa-next.exe")
    run(parser.parse_args().engine)
