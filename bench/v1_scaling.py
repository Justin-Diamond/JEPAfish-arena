"""Time the JEPAfish v1 release on the 48 shared positions and score its moves."""

import argparse
import hashlib
import json
import random
import statistics
import time
from pathlib import Path

import chess
import chess.engine

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXE = ROOT / "release/JEPAfish-v1/JEPAfish-v1.exe"
DEFAULT_SF = ROOT / ".rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe"
SOURCE = ROOT / "runs/common.json"
DATA = ROOT / "bench/v1_scaling.json"
REPORT = ROOT / "V1_SPEED.md"
BUDGETS = (20, 50, 200, 650)
NODES, CAP = 60000, 1000
OPTIONS = {"Threads": 1, "Hash": 16}
JUDGE = {**OPTIONS, "UCI_LimitStrength": False, "Skill Level": 20}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample(exe, rows):
    with chess.engine.SimpleEngine.popen_uci(
        str(exe), cwd=str(exe.parent), timeout=30
    ) as uci:
        if (
            uci.id.get("name") != "JEPAfish v1"
            or uci.options["Mode"].default != "foresight"
        ):
            raise ValueError("Expected a JEPAfish v1 release with foresight enabled")
        uci.configure(OPTIONS)
        uci.ping()
        uci.play(chess.Board(), chess.engine.Limit(nodes=1000))
        for i, row in enumerate(rows):
            board = chess.Board(row["fen"])
            row["runs"] = {}
            # Rotate the starting budget so each budget occupies each slot 12 times.
            k = i % len(BUDGETS)
            for ms in BUDGETS[k:] + BUDGETS[:k]:
                start = time.perf_counter_ns()
                result = uci.play(
                    board,
                    chess.engine.Limit(time=ms / 1000),
                    game=object(),
                    info=chess.engine.INFO_ALL,
                )
                wall_ns = time.perf_counter_ns() - start
                info = result.info
                extra = json.loads(info["string"].removeprefix("jepa "))
                if result.move not in board.legal_moves or extra["mode"] != "foresight":
                    raise ValueError("Unexpected move or engine mode")
                row["runs"][str(ms)] = {
                    "move": result.move.uci(),
                    "wall_ns": wall_ns,
                    "search_ms": round(info["time"] * 1000),
                    "nodes": info["nodes"],
                    "depth": info["depth"],
                    "seldepth": info["seldepth"],
                    "horizon": extra["horizon"],
                    "nps": info["nps"],
                }
            if (i + 1) % 8 == 0:
                print("Measured", i + 1, "of", len(rows), flush=True)
        uci.quit()


def forced_score(sf, board, move):
    result = sf.play(
        board,
        chess.engine.Limit(nodes=NODES),
        game=object(),
        root_moves=[move],
        info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC,
    )
    if result.move != move:
        raise ValueError("Judge returned a different move")
    score = result.info["score"].pov(board.turn)
    return {
        "move": move.uci(),
        "cp": max(-CAP, min(CAP, score.score(mate_score=100000))),
        "mate": score.mate(),
        "depth": result.info["depth"],
        "nodes": result.info["nodes"],
    }


def score(sf_exe, rows):
    with chess.engine.SimpleEngine.popen_uci(
        str(sf_exe), cwd=str(sf_exe.parent), timeout=60
    ) as sf:
        if sf.id.get("name") != "Stockfish 19":
            raise ValueError("Expected Stockfish 19")
        sf.configure(JUDGE)
        sf.ping()
        for row in rows:
            board = chess.Board(row["fen"])
            best = row["best"]
            played = row.pop("played")
            used = {}
            for run in row["runs"].values():
                move = run["move"]
                if move not in played:
                    played[move] = forced_score(sf, board, chess.Move.from_uci(move))
                used[move] = played[move]
                run["match"] = move == best["move"]
                run["loss_cp"] = (
                    0
                    if run["match"]
                    else max(0, min(CAP, best["cp"] - played[move]["cp"]))
                )
            row["played"] = used
        sf.quit()


def summary(rows, ms):
    runs = [r["runs"][str(ms)] for r in rows]
    n = len(runs)
    matches = sum(t["match"] for t in runs)
    nodes = sum(t["nodes"] for t in runs)
    wall = sum(t["wall_ns"] for t in runs)
    search = sum(t["search_ms"] for t in runs)
    return {
        "ms": ms,
        "n": n,
        "depth": round(statistics.mean(t["depth"] for t in runs), 3),
        "seldepth": round(statistics.mean(t["seldepth"] for t in runs), 3),
        "nodes": round(nodes / n, 2),
        "wall_ms": round(wall / 1e6 / n, 3),
        "search_ms": round(search / n, 3),
        "search_nps": round(nodes * 1000 / search),
        "wall_nps": round(nodes * 1e9 / wall),
        "best_n": matches,
        "best_pct": round(100 * matches / n, 3),
        "acpl": round(statistics.mean(t["loss_cp"] for t in runs), 4),
        "median_cp": statistics.median(t["loss_cp"] for t in runs),
        "ge100_n": sum(t["loss_cp"] >= 100 for t in runs),
    }


def report(data):
    rows = data["positions"]
    stats = [summary(rows, ms) for ms in BUDGETS]
    if stats != data["summary"]:
        raise ValueError("Stored metrics disagree with the raw searches")
    pairs = [(r["runs"]["20"], r["runs"]["650"]) for r in rows]
    changes = [b["loss_cp"] - a["loss_cp"] for a, b in pairs]
    deeper = sum(b["depth"] > a["depth"] for a, b in pairs)
    changed = sum(a["move"] != b["move"] for a, b in pairs)
    rng = random.Random(701)
    boot = sorted(
        sum(rng.choices(changes, k=len(rows))) / len(rows) for _ in range(10000)
    )
    table = [
        f"| {s['ms']} | {s['depth']:.2f} | {s['seldepth']:.2f} | {s['nodes']:,.0f} "
        f"| {s['search_ms']:.2f} | {s['wall_ms']:.2f} | {s['search_nps']:,} "
        f"| {s['best_n']}/48 ({s['best_pct']:.1f}%) | {s['acpl']:.2f} | {s['ge100_n']} |"
        for s in stats
    ]
    lines = [
        "# JEPAfish v1 search speed and move quality",
        "",
        (
            f"At 650 ms the release completed a deeper search on **{deeper} of 48 positions** than at 20 ms. "
            f"Mean depth rose from {stats[0]['depth']:.2f} to {stats[-1]['depth']:.2f} plies. "
            f"The chosen move changed on {changed} boards."
        ),
        "",
        "| Budget (ms) | Depth | Selective depth | Nodes | Search (ms) | Wall (ms) | Search nodes/s | Best move | ACPL | ≥100 cp |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        *table,
        "",
        (
            "Depth, selective depth, nodes and times are means per move. Depth counts completed iterations "
            "in plies. Selective depth measures the deepest line explored. Search nodes/s divides total nodes "
            "by total engine-reported search time. Wall time includes the UCI exchange and the fresh-game reset. "
            "The engine can stop early when its preferred move stays stable or time is too short for another iteration."
        ),
        "",
        (
            "Best move counts exact matches with the judge. ACPL is average centipawn loss. Lower is better. "
            "The last column counts losses of at least 100 centipawns."
        ),
        "",
        "## How much did the extra search help?",
        "",
        (
            f"At 650 ms the judge assigned a smaller loss on {sum(x < 0 for x in changes)} boards, "
            f"a larger loss on {sum(x > 0 for x in changes)} and the same loss on {changes.count(0)}. "
            f"The mean change from 20 to 650 ms was **{statistics.mean(changes):+.2f} cp**. "
            f"A 95% paired bootstrap interval runs from {boot[249]:+.2f} to {boot[9749]:+.2f} cp. "
            "It includes zero, so the sample leaves the size and direction of the quality change uncertain. "
            "The interval resamples 48 boards with replacement 10,000 times using seed 701 and takes the "
            "2.5th and 97.5th percentiles. It does not capture timing variation or judge error."
        ),
        "",
        "## Protocol and limitations",
        "",
        (
            "The released JEPAfish v1 executable ran in its default foresight mode with one search thread and "
            "16 MiB of hash. After one 1,000-node warm-up, it searched one board and budget at a time. "
            "Each search started a fresh UCI game. Budget order rotated across the 48 boards so each budget "
            "went first 12 times. The same 12 early, 24 middlegame and 12 endgame positions were used at all "
            "four budgets, with equal numbers of White and Black turns per phase."
        ),
        "",
        (
            "The shared-position benchmark supplied Stockfish 19 scores at 60,000 nodes per search. "
            "Each board has an unrestricted reference search and a separate search forcing each chosen move. "
            "The script reuses matching cached scores and runs any missing forced searches with the same judge "
            "binary, one thread, a fresh game and 16 MiB of hash. It caps mover scores at ±1,000 cp, including "
            "mates. Exact agreement costs zero. Other losses equal the unrestricted score minus the forced "
            "score, clipped to 0–1,000 cp. A forced search can score higher because it concentrates the budget "
            "on one move."
        ),
        "",
        (
            "This is a separate timing run. Its 20 ms result can differ from the championship workbook. "
            "The sample has one search per board and budget. Timing, system load and a few costly moves "
            "can affect the means. These results cannot establish a change in Elo."
        ),
        "",
        "## Reproduce",
        "",
        (
            "The [raw results](bench/v1_scaling.json) include the FENs, moves, times, node counts, judge "
            "scores and binary checksums. The [script](bench/v1_scaling.py) uses python-chess. From the "
            "project root, run `python bench/v1_scaling.py --report-only` to regenerate this report without "
            "searching. To make a fresh measurement, use `python bench/v1_scaling.py --exe PATH_TO_JEPAFISH "
            "--stockfish PATH_TO_STOCKFISH_19 --source bench/v1_scaling.json` with the bundled model and "
            "predictor beside the release executable. A fresh run replaces both result files."
        ),
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    parser.add_argument("--stockfish", type=Path, default=DEFAULT_SF)
    parser.add_argument(
        "--source", type=Path, default=SOURCE if SOURCE.exists() else DATA
    )
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    if args.report_only:
        report(json.loads(DATA.read_bytes()))
        return
    source = json.loads(args.source.read_bytes())
    method = source["method"]
    if (
        not source["complete"]
        or method["nodes"] != NODES
        or method["cap_cp"] != CAP
        or method["options"] != JUDGE
        or method["judge_sha256"] != digest(args.stockfish)
    ):
        raise ValueError(
            "Expected the completed 60,000-node Stockfish 19 shared-position run"
        )
    rows = [
        {k: r[k] for k in ("source", "fen", "phase", "side", "ply", "best", "played")}
        for r in source["positions"]
    ]
    if len(rows) != 48 or len({row["fen"] for row in rows}) != 48:
        raise ValueError("Expected exactly 48 unique positions")
    exe = args.exe.resolve()
    assets = [exe, exe.with_suffix(".nnue"), exe.with_suffix(".nnue.pred")]
    settings = {
        "engine": "JEPAfish v1",
        "engine_sha256": {f.name: digest(f) for f in assets},
        "engine_options": OPTIONS,
        "mode": "foresight",
        "budgets_ms": BUDGETS,
        "nodes": NODES,
        "judge": "Stockfish 19",
        "judge_sha256": method["judge_sha256"],
        "options": JUDGE,
        "cap_cp": CAP,
        "python_chess": chess.__version__,
        "source_seed": method.get("seed", method.get("source_seed")),
    }
    sample(exe, rows)
    score(args.stockfish.resolve(), rows)
    stats = [summary(rows, ms) for ms in BUDGETS]
    print(json.dumps(stats, indent=2), flush=True)
    data = {"complete": True, "method": settings, "summary": stats, "positions": rows}
    interim = DATA.with_suffix(".tmp")
    interim.write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    interim.replace(DATA)
    report(data)


if __name__ == "__main__":
    main()
