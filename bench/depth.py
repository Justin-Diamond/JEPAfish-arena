"""Measure cold-hash depth costs on a reproducible mix of chess positions."""

import argparse
import io
import json
import random
import statistics
import time
from contextlib import ExitStack
from pathlib import Path

import chess.pgn
from speed import ROOT, digest, memory, openings, read, send, start


def positions(path, count, seed):
    selected = []
    seen = set()

    def add(stage, source, board):
        key = tuple(board.fen().split()[:4])
        if key in seen or not board.is_valid() or board.is_game_over():
            raise ValueError(f"Invalid or duplicate start from {source}")
        seen.add(key)
        selected.append(
            {
                "stage": stage,
                "source": source,
                "ply": board.ply(),
                "fen": board.fen(),
                "pieces": board.occupied.bit_count(),
            }
        )

    for name, board in openings(path, count, seed):
        add("opening", f"{path.name} / {name}", board)
    rng = random.Random(seed)
    rounds = list(range(1, 601))
    rng.shuffle(rounds)
    for stage in ("middlegame", "late"):
        taken = 0
        while taken < count:
            if not rounds:
                raise ValueError("Insufficient eligible replays from test 33")
            i = rounds.pop()
            replay = ROOT / "runs/replays" / f"33-{i}.json"
            pgn = json.loads(replay.read_text(encoding="utf-8"))["pgn"]
            game = chess.pgn.read_game(io.StringIO(pgn))
            if not game or game.errors or game.headers["Round"] != str(i):
                raise ValueError(f"Invalid source PGN {replay}")
            board = game.board()
            candidates = []
            for move in game.mainline_moves():
                board.push(move)
                n = board.occupied.bit_count()
                if stage == "middlegame":
                    eligible = 34 <= board.ply() <= 62 and n >= 18
                else:
                    eligible = board.ply() >= 60 and n <= 12
                if (
                    eligible
                    and board.ply() % 2 == taken % 2
                    and board.legal_moves.count() >= 2
                ) and (
                    tuple(board.fen().split()[:4]) not in seen
                    and not board.is_game_over()
                ):
                    candidates.append(board.copy(stack=False))
            if candidates:
                add(stage, f"OpenBench 33 / game {i}", rng.choice(candidates))
                taken += 1
    return selected


def measure(proc, fen, depth, mode):
    board = chess.Board(fen)
    send(proc, "ucinewgame")
    send(proc, "position fen " + fen)
    send(proc, "isready")
    if read(proc) != "readyok":
        raise RuntimeError("Engine not ready")
    last = telemetry = None
    t0 = time.perf_counter_ns()
    send(proc, f"go depth {depth}")
    while True:
        line = read(proc)
        if line.startswith("bestmove "):
            elapsed = time.perf_counter_ns() - t0
            break
        if line.startswith("info depth "):
            last = line
        elif line.startswith("info string jepa "):
            telemetry = line.removeprefix("info string jepa ")
    if not last or not telemetry or json.loads(telemetry)["mode"] != mode:
        raise RuntimeError(f"Missing {mode} report")
    move = line.split()[1]
    if chess.Move.from_uci(move) not in board.legal_moves:
        raise ValueError(f"Illegal move {move} for {fen}")
    words = last.split()
    row = {k: int(words[words.index(k) + 1]) for k in ("depth", "seldepth", "nodes")}
    score = words.index("score") + 1
    row.update(
        requested_depth=depth,
        wall_ns=elapsed,
        bestmove=move,
        score=" ".join(words[score : score + 2]),
    )
    return row


def summary(samples, depths):
    rows = []
    for index, depth in enumerate(depths):
        searches = [sample["searches"][index] for sample in samples]
        times = [s["wall_ns"] for s in searches]
        total = sum(s["nodes"] for s in searches)
        matches = None
        if index + 1 < len(depths):
            for sample, search in zip(samples, searches):
                search["agrees_next"] = (
                    search["bestmove"] == sample["searches"][index + 1]["bestmove"]
                )
            matches = sum(s["agrees_next"] for s in searches)
        rows.append(
            {
                "depth": depth,
                "completed": sum(s["depth"] == depth for s in searches),
                "median_seldepth": statistics.median(s["seldepth"] for s in searches),
                "nodes": total,
                "median_nodes": statistics.median(s["nodes"] for s in searches),
                "wall_seconds": sum(times) / 1e9,
                "median_ms": statistics.median(times) / 1e6,
                "mean_ms": statistics.mean(times) / 1e6,
                "wall_nps": round(total * 1e9 / sum(times)),
                "same_move_next": matches,
                "agreement": None if matches is None else matches / len(samples),
            }
        )
    return rows


def markdown(result):
    memory_bytes = result.get("peak_working_set_bytes")
    lines = [
        "# Search depth benchmark",
        "",
        (
            f"{result['model']} in {result['mode']} mode on {len(result['positions'])} distinct positions. "
            f"One search thread, {result['hash_mib']} MiB of hash cleared before every search."
        ),
        "",
        "| Requested depth | Reached | Median selective depth | Median nodes | Median ms | Mean ms | Nodes/s | Same move at next depth |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in result["summary"]:
        same = f"{r['agreement']:.1%}" if r["agreement"] is not None else "—"
        lines.append(
            f"| {r['depth']} | {r['completed']}/{len(result['positions'])} | {r['median_seldepth']:g} "
            f"| {r['median_nodes']:,} | {r['median_ms']:.3f} | {r['mean_ms']:.3f} | {r['wall_nps']:,} | {same} |"
        )
    if memory_bytes:
        lines.extend(
            [
                "",
                f"Peak working set was {memory_bytes / 2**20:.2f} MiB for the engine process.",
            ]
        )
    lines += [
        "",
        (
            "Timing runs from go to bestmove, including UCI transfer. Warmup, setup and clearing are excluded. "
            "A forced mate can end search early. Agreement measures move stability. Use matches to assess playing strength."
        ),
        "",
        "## Positions",
        "",
        (
            f"Seed {result['seed']}. Openings are spread across first replies. Middlegames use plies 34–62 "
            "with at least 18 pieces. Late positions have at most 12 pieces from ply 60 onward. Each replay "
            "contributes at most one position, with at least two legal moves. FEN starts omit repetition history."
        ),
        "",
        "| Stage | Source | Ply | FEN |",
        "|---|---|---:|---|",
    ]
    for p in result["positions"]:
        lines.append(f"| {p['stage']} | {p['source']} | {p['ply']} | {p['fen']} |")
    return "\n".join(lines) + "\n"


def run(args):
    samples = positions(args.book, args.per_phase, args.seed)
    depths = range(2, args.max_depth + 1)
    with ExitStack() as stack:
        proc = start(stack, args.engine, args.model, args.mode, args.hash)
        measure(proc, chess.STARTING_FEN, 3, args.mode)
        for sample in samples:
            sample["searches"] = [
                measure(proc, sample["fen"], d, args.mode) for d in depths
            ]
        usage = memory({"engine": proc}).get(proc.pid, {})
    result = {
        "engine": args.engine.name,
        "engine_sha256": digest(args.engine),
        "model": args.model.name,
        "model_sha256": digest(args.model),
        "mode": args.mode,
        "seed": args.seed,
        "hash_mib": args.hash,
        "threads": 1,
        "book_sha256": digest(args.book),
        **usage,
        "summary": summary(samples, depths),
        "positions": samples,
    }
    for dest in (args.output, args.markdown):
        dest.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    args.markdown.write_text(markdown(result), encoding="utf-8")
    print(json.dumps({"summary": result["summary"], **usage}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "engine/jepa.exe")
    parser.add_argument("--model", type=Path, default=ROOT / "models/hq-jepa.nnue")
    parser.add_argument("--mode", choices=["heuristic", "tuned"], default="heuristic")
    parser.add_argument("--hash", type=int, default=16)
    parser.add_argument("--book", type=Path, default=ROOT / "bench/combined.txt")
    parser.add_argument("--seed", type=int, default=81)
    parser.add_argument("--per-phase", type=int, default=16)
    parser.add_argument("--max-depth", type=int, default=7)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/depth.json")
    parser.add_argument("--markdown", type=Path, default=ROOT / "DEPTH.md")
    options = parser.parse_args()
    if (
        not 1 <= options.hash <= 512
        or not 2 <= options.max_depth <= 64
        or options.per_phase <= 0
    ):
        parser.error(
            "Specify 1-512 MiB hash, at least one position per phase, and depth 2-64"
        )
    run(options)
