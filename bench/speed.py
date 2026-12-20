"""Compare two local JEPA binaries, excluding startup, position setup and hash clearing."""

import argparse
import json
import os
import random
import statistics
import subprocess
import time
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path

import chess
from openbench_local import ROOT, digest

FIELDS = ("score", "bestmove", "pv", "depth", "nodes")


def openings(path, count, seed):
    # Spread the sample over two-ply opening families before drawing a second
    # position in any one family.
    groups = defaultdict(list)
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        label, moves = line.split("|", 1)
        board = chess.Board()
        for move in moves.split():
            board.push_san(move)
        groups[tuple(moves.split()[:2])].append((label.strip(), board))
    rng = random.Random(seed)
    for group in groups.values():
        rng.shuffle(group)
    result = []
    while len(result) < count:
        choices = [g for g in groups.values() if g]
        if not choices:
            raise ValueError("Requested more starts than supplied by the opening book")
        rng.shuffle(choices)
        result.extend(g.pop() for g in choices[: count - len(result)])
    return result


def send(p, line):
    p.stdin.write(line + "\n")
    p.stdin.flush()


def read(p):
    line = p.stdout.readline()
    if not line or line.startswith("info string ERROR"):
        raise RuntimeError(line.strip() or "Engine exited unexpectedly")
    return line.strip()


def start(stack, exe, model, mode, hash_mb):
    proc = stack.enter_context(
        subprocess.Popen(
            [str(exe.resolve(strict=True))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
    )
    stack.callback(send, proc, "quit")
    send(proc, "uci")
    while read(proc) != "uciok":
        pass
    for name, value in (
        ("Hash", hash_mb),
        ("Threads", 1),
        ("Model", model.resolve(strict=True)),
        ("Mode", mode),
    ):
        send(proc, f"setoption name {name} value {value}")
    return proc


def search(proc, board, nodes, mode, *, depth=None, with_report=False):
    send(proc, "ucinewgame")
    send(proc, "position startpos moves " + " ".join(m.uci() for m in board.move_stack))
    send(proc, "isready")
    if read(proc) != "readyok":
        raise RuntimeError("Unexpected JEPA ready response")
    last = telemetry = None
    start_ns = time.perf_counter_ns()
    send(proc, f"go depth {depth}" if depth is not None else f"go nodes {nodes}")
    while True:
        line = read(proc)
        if line.startswith("bestmove "):
            wall_ns = time.perf_counter_ns() - start_ns
            break
        if line.startswith("info depth "):
            last = line
        if line.startswith("info string jepa "):
            telemetry = line.removeprefix("info string jepa ")
    if not last or not telemetry or json.loads(telemetry)["mode"] != mode:
        raise RuntimeError(f"Missing search report in {mode} mode")
    if depth is not None:
        count = board.legal_moves.count() if mode == "foresight" else 0
        if json.loads(telemetry)["predictions"] != count:
            raise RuntimeError("Unexpected number of forecasts")
    fields = last.split()
    score = fields.index("score") + 1
    best = line.split()[1]
    if chess.Move.from_uci(best) not in board.legal_moves:
        raise ValueError(f"Illegal move {best}")
    return {
        **({"report": json.loads(telemetry)} if with_report else {}),
        "wall_ns": wall_ns,
        "score": " ".join(fields[score : score + 2]),
        "bestmove": best,
        "pv": fields[fields.index("pv") + 1 :],
        "depth": int(fields[fields.index("depth") + 1]),
        "nodes": int(fields[fields.index("nodes") + 1]),
    }


def memory(processes):
    if os.name != "nt":
        return {}
    ids = ",".join(str(proc.pid) for proc in processes.values())
    command = (
        f"Get-Process -Id {ids} | "
        "Select-Object Id,PeakWorkingSet64,WorkingSet64,PrivateMemorySize64 | ConvertTo-Json -Compress"
    )
    rows = json.loads(
        subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    )
    # ConvertTo-Json emits an object rather than an array for a single process.
    if isinstance(rows, dict):
        rows = [rows]
    return {
        row["Id"]: {
            "peak_working_set_bytes": row["PeakWorkingSet64"],
            "working_set_bytes": row["WorkingSet64"],
            "private_bytes": row["PrivateMemorySize64"],
        }
        for row in rows
    }


def run(args):
    starts = openings(args.book, args.positions, args.seed)
    players = {
        "reference": (args.reference, "heuristic"),
        "candidate": (args.candidate, "heuristic"),
    }
    if args.tuned:
        players["tuned"] = (args.candidate, "tuned")
    trials = []
    with ExitStack() as stack:
        procs = {
            k: start(stack, exe, args.model, mode, args.hash)
            for k, (exe, mode) in players.items()
        }
        for k, proc in procs.items():
            search(proc, starts[0][1], args.nodes, players[k][1])
        for rep in range(args.repeats):
            for i, (label, board) in enumerate(starts):
                order = list(procs)
                if args.tuned:
                    offset = i % len(order)
                    order = order[offset:] + order[:offset]
                if (rep + i) % 2:
                    order.reverse()
                row = {"opening": label, "repeat": rep + 1, "order": order}
                for k in order:
                    row[k] = search(procs[k], board, args.nodes, players[k][1])
                trials.append(row)
        usage = memory(procs)
    mismatches = []
    for row in trials:
        changes = [f for f in FIELDS if row["reference"][f] != row["candidate"][f]]
        if changes:
            mismatches.append(
                {"opening": row["opening"], "repeat": row["repeat"], "fields": changes}
            )
    summary = {}
    for k, (exe, mode) in players.items():
        nodes = sum(t[k]["nodes"] for t in trials)
        ns = sum(t[k]["wall_ns"] for t in trials)
        summary[k] = {
            "engine": exe.name,
            "sha256": digest(exe),
            "mode": mode,
            "nodes": nodes,
            "wall_seconds": ns / 1e9,
            "wall_nps": round(nodes * 1e9 / ns),
            "median_ms": statistics.median(t[k]["wall_ns"] for t in trials) / 1e6,
            "speedup_vs_reference": round(
                nodes * 1e9 / ns / summary["reference"]["wall_nps"], 5
            )
            if k != "reference"
            else 1,
            **usage.get(procs[k].pid, {}),
        }
    result = {
        "book": args.book.name,
        "book_sha256": digest(args.book),
        "model": args.model.name,
        "model_sha256": digest(args.model),
        "predictor_sha256": digest(Path(str(args.model) + ".pred")),
        "positions": len(starts),
        "repeats": args.repeats,
        "threads": 1,
        "hash_mib": args.hash,
        "node_limit": args.nodes,
        "seed": args.seed,
        "timing": "Wall time from go to bestmove. New game, hash reset and setup excluded. One search at a time.",
        "summary": summary,
        "parity": {"checked": len(trials), "fields": FIELDS, "mismatches": mismatches},
        "trials": trials,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"summary": summary, "mismatches": len(mismatches)}, indent=2))
    return bool(mismatches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reference", type=Path, default=ROOT / "engine/jepa-reference.exe"
    )
    parser.add_argument("--candidate", type=Path, default=ROOT / "engine/jepa.exe")
    parser.add_argument("--model", type=Path, default=ROOT / "models/refined.nnue")
    parser.add_argument("--book", type=Path, default=ROOT / "bench/combined.txt")
    parser.add_argument("--positions", type=int, default=32)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--nodes", type=int, default=60000)
    parser.add_argument("--hash", type=int, default=16)
    parser.add_argument("--seed", type=int, default=81)
    parser.add_argument(
        "--tuned",
        action="store_true",
        help="Also benchmark candidate in tuned mode without parity checks",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "runs/speed.json")
    options = parser.parse_args()
    if (
        min(options.nodes, options.repeats, options.positions) < 1
        or not 1 <= options.hash <= 512
    ):
        parser.error("Use positive sample sizes and 1-512 MiB hash")
    raise SystemExit(run(options))
