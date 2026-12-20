"""Compare fixed and root-selected JEPA forecasts on cold, fixed-node searches."""

import argparse
import json
from contextlib import ExitStack
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import chess

from influence import BOOK, positions
from speed import ROOT, digest, read, send, start

COUNT, NODES, HASH = 200, 8000, 16
MODES = ("guided", "foresight")


@dataclass(frozen=True)
class Experiment:
    engine: Path
    fixed: Path
    flex: Path
    horizons: tuple[int, int, int]
    report: Path


FOUR = Experiment(ROOT / "engine/jepa.exe", ROOT / "models/arena.nnue",
                  ROOT / "models/flex.nnue", (2, 4, 8), ROOT / "FLEX_PROFILE.md")
SIX = Experiment(ROOT / "engine/jepa.exe", ROOT / "models/fixed6.nnue",
                 ROOT / "models/flex6.nnue", (4, 6, 8), ROOT / "FLEX6_PROFILE.md")


def select(board, horizons):
    tactical, normal, quiet = horizons
    legal = list(board.legal_moves)
    captures = sum(board.is_capture(move) for move in legal)
    if board.is_check() or any(move.promotion for move in legal) or captures >= 4:
        return tactical
    return quiet if captures == 0 else normal


def inputs(exp):
    fixed_pred = Path(str(exp.fixed) + ".pred")
    pack = Path(str(exp.flex) + ".pred")
    if exp.fixed.read_bytes() != exp.flex.read_bytes():
        raise ValueError("Evaluator weights differ")
    heads = [(ROOT / f"models/horizon{h}.pred").read_bytes() for h in exp.horizons]
    if any(len(head) != 66112 * 4 for head in heads) or pack.read_bytes() != b"".join(heads):
        raise ValueError(f"Expected predictors in order {exp.horizons}")
    if heads[1] != fixed_pred.read_bytes():
        raise ValueError("Shared predictor differs from the fixed control")
    return {path.name: digest(path) for path in (exp.engine, BOOK, exp.fixed, exp.flex, fixed_pred, pack)}


def search(proc, board, mode, horizon):
    # ucinewgame clears the hash, history and killer moves. Restore game history separately.
    send(proc, "ucinewgame")
    if board.move_stack:
        send(proc, "position startpos moves " + " ".join(m.uci() for m in board.move_stack))
    else:
        send(proc, "position fen " + board.fen())
    send(proc, "isready")
    if read(proc) != "readyok":
        raise RuntimeError("Engine not ready")
    send(proc, f"go nodes {NODES}")
    info = meta = None
    while True:
        line = read(proc)
        if line.startswith("bestmove "):
            move = board.parse_uci(line.split()[1])
            break
        if line.startswith("info depth "):
            info = line.split()
        if line.startswith("info string jepa "):
            if meta is not None:
                raise RuntimeError("Multiple root reports")
            meta = json.loads(line.removeprefix("info string jepa "))
    if not info or not meta or meta["mode"] != mode or move not in board.legal_moves:
        raise RuntimeError(f"Bad {mode} search at {board.fen()}")
    if meta.get("horizon") != horizon or meta["predictions"] != board.legal_moves.count():
        raise RuntimeError(f"Expected horizon {horizon} and one forecast per move at {board.fen()}: {meta}")
    k = info.index("score") + 1
    nodes = int(info[info.index("nodes") + 1])
    if nodes != NODES and not (0 < nodes < NODES and info[k] == "mate"):
        raise RuntimeError(f"Unexpected search size {nodes} at {board.fen()}")
    pv = info[info.index("pv") + 1:]
    if not pv or pv[0] != move.uci():
        raise RuntimeError("PV and chosen move disagree")
    return {
        "move": move.uci(),
        "san": board.san(move),
        "score": " ".join(info[k:k + 2]),
        "depth": int(info[info.index("depth") + 1]),
        "nodes": nodes,
        "pv": pv,
        "meta": meta,
    }


def profile(exp):
    tactical, normal, _ = exp.horizons
    rows = []
    with ExitStack() as stack:
        engines = {
            (mode, model): start(stack, exp.engine, model, mode, HASH)
            for mode in MODES for model in (exp.fixed, exp.flex)
        }
        for name, board in islice(positions(), COUNT):
            h = select(board, exp.horizons)
            for mode in MODES:
                a = search(engines[mode, exp.fixed], board, mode, normal)
                b = search(engines[mode, exp.flex], board, mode, h)
                if h == normal and a != b:
                    raise RuntimeError(f"{normal}-ply mismatch at {name}, {mode}: {a} vs {b}")
                for key in ("current", "blendCp"):
                    if a["meta"][key] != b["meta"][key]:
                        raise RuntimeError(f"Static readout changed at {name}, {mode}")
                rows.append((mode, h, name, a, b))
        if len(rows) != COUNT * len(MODES):
            raise RuntimeError("Insufficient unique openings")
        # Separate probes for cases absent or rare in opening books.
        for fen, expected in [
            ("4r2k/8/8/8/8/8/8/4K3 w - - 0 1", tactical),  # check, no capture
            ("7k/P7/8/8/8/8/8/4K3 w - - 0 1", tactical),  # quiet promotion
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", normal),  # en passant
        ]:
            board = chess.Board(fen)
            if select(board, exp.horizons) != expected:
                raise RuntimeError(f"Incorrect selector fixture {fen}")
            for mode in MODES:
                search(engines[mode, exp.flex], board, mode, expected)
    return rows


def render(exp, rows, hashes):
    tactical, normal, quiet = exp.horizons
    fixed, flex = exp.fixed.stem.capitalize(), exp.flex.stem.capitalize()
    by_mode = {mode: [row for row in rows if row[0] == mode] for mode in MODES}
    changed = [row for row in rows if row[3]["move"] != row[4]["move"]]
    counts = {h: sum(r[1] == h for r in by_mode["guided"]) for h in exp.horizons}
    switched = COUNT - counts[normal]
    predictions = sum(r[3]["meta"]["predictions"] for r in by_mode["guided"])
    lines = [
        f"# Does a variable JEPA horizon change the move? {fixed} vs {flex}",
        "",
        f"{flex} selected a different forecast horizon on **{switched} of {COUNT} openings**. "
        f"The recommended move changed in **{len(changed)} of {len(rows)} paired comparisons** "
        "across two search modes. A changed recommendation measures influence. "
        "These searches do not establish which move is stronger.",
        "",
        f"## Fixed {normal}-ply forecasts versus {flex}",
        "",
        "Guided uses forecast values to order candidate moves. Foresight uses the predicted "
        "change in value to adjust the root score by at most 16 centipawns. The horizon is "
        "the distance predicted from each candidate position. Search depth counts completed "
        "iterations of the chess search.",
        "",
        f"| Mode | {flex} horizon | Positions | Move changes | Score changes | Depth changes | Deeper / shallower | PV changes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, group in by_mode.items():
        for h in (*exp.horizons, None):
            pairs = [(a, b) for _, selected, _, a, b in group if h is None or h == selected]
            changed_fields = {
                field: sum(a[field] != b[field] for a, b in pairs)
                for field in ("move", "score", "depth", "pv")
            }
            deeper = sum(b["depth"] > a["depth"] for a, b in pairs)
            shallower = changed_fields["depth"] - deeper
            lines.append(
                f"| {mode.title()} | {h or 'All'} | {len(pairs)} | {changed_fields['move']} | "
                f"{changed_fields['score']} | {changed_fields['depth']} | {deeper} / {shallower} | "
                f"{changed_fields['pv']} |"
            )
    lines += [
        "",
        "Each row counts positions where the two runs differed. A score change can occur "
        "even when the move stays the same. PV means the principal variation, the engine’s "
        f"preferred continuation. Deeper and shallower refer to {flex} relative to the fixed run.",
        "",
        "## Every changed move",
        "",
        f"Scores use the side to move’s perspective. The arrow goes from {fixed} to {flex}.",
        "",
        f"| Opening | Mode | {flex} horizon | Move | Score | Depth |",
        "|---|---|---:|---|---|---|",
    ]
    for mode, h, name, a, b in changed:
        lines.append(
            f"| {name} | {mode.title()} | {h} | {a['san']} → {b['san']} | "
            f"{a['score']} → {b['score']} | {a['depth']} → {b['depth']} |"
        )
    lines += [
        "",
        "## Selector and control checks",
        "",
        f"- The engine selects one horizon at the root and reuses it for all legal candidates. "
        f"An independent python-chess calculation agreed with every reported horizon. "
        f"Both models made one search forecast per legal move, {predictions:,} per model per mode.",
        f"- The selector chooses {tactical} plies when in check, when there is a legal promotion "
        f"or when at least four legal captures are available ({counts[tactical]} positions). "
        f"Otherwise zero captures gives {quiet} plies ({counts[quiet]} positions), "
        f"and one to three captures gives {normal} ({counts[normal]} positions).",
        f"- Separate probes in both modes confirmed {tactical} plies for check and for a quiet "
        f"promotion, and {normal} for a position whose sole capture is en passant. "
        "These six searches are excluded from the tables.",
        f"- All {counts[normal] * len(MODES)} {normal}-ply comparisons matched exactly on the move, "
        "score, depth, node count, PV and JEPA telemetry. Static concept estimates and the "
        "evaluation blend matched at every horizon.",
        f"- The evaluator weights are byte-identical. {flex} contains the {tactical}-, {normal}- and "
        f"{quiet}-ply predictors in that order. Its middle block matches {fixed}’s predictor byte for byte.",
        "",
        "## Reproduction",
        "",
        f"Run `.venv/Scripts/python.exe -B bench/flex_profile.py{' --six' if exp == SIX else ''}` from the repository root. "
        f"The script uses the first {COUNT} unique legal positions in [combined.txt](bench/combined.txt) "
        f"in file order. Each of the {2 * len(rows)} searches gets one thread, a fresh {HASH} MiB hash "
        f"and an {NODES:,}-node limit. Before every search, `ucinewgame` clears the hash, history "
        "heuristic and killer moves. The same opening move sequence restores the game history.",
        "",
        "| Input | SHA-256 |",
        "|---|---|",
    ]
    lines.extend(f"| `{name}` | `{value}` |" for name, value in hashes.items())
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--six", action="store_true", help="Compare fixed 6 with adaptive 4, 6 and 8")
    exp = SIX if parser.parse_args().six else FOUR
    hashes = inputs(exp)
    rows = profile(exp)
    if inputs(exp) != hashes:
        raise RuntimeError("Input files changed during the experiment")
    exp.report.write_text(render(exp, rows, hashes), encoding="utf-8")
    print(f"Wrote {len(rows)} paired comparisons to {exp.report.name}")
