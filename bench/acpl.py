"""Sample recorded OpenBench decisions and judge them with cold Stockfish searches."""

import argparse
import hashlib
import io
import json
import random
import statistics
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from queue import SimpleQueue

import chess
import chess.engine
import chess.pgn

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
STOCKFISH = ROOT / ".rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe"
SIDES = ("dev", "base")
CAP = 1000
OPTIONS = {"Threads": 1, "Hash": 16, "UCI_LimitStrength": False, "Skill Level": 20}


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def sample(eligible, opening, color):
    # Use a stable percentile within each half, independent of engine and result.
    split = (len(eligible) + 1) // 2
    for stage, group in (("early", eligible[:split]), ("late", eligible[split:])):
        if group:
            seed = f"acpl-v1|{opening}|{color}|{stage}".encode()
            rank = int.from_bytes(hashlib.sha256(seed).digest()[:8], "big")
            yield group[(rank * len(group)) >> 64], stage


def evaluate(sf, board, nodes, forced=None):
    # A fresh game token sends ucinewgame and waits for readyok before each search.
    result = sf.play(
        board,
        chess.engine.Limit(nodes=nodes),
        game=object(),
        root_moves=[forced] if forced else None,
        info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC,
    )
    if result.move not in board.legal_moves or (forced and result.move != forced):
        raise RuntimeError(f"Invalid judge move at {board.fen()}")
    score = result.info["score"].pov(board.turn)
    cp = max(-CAP, min(CAP, score.score(mate_score=100000)))
    return {
        "move": result.move.uci(),
        "cp": cp,
        "mate": score.mate(),
        "depth": result.info["depth"],
        "nodes": result.info["nodes"],
    }


def decision(sf, board, move, side, stage, nodes):
    best = evaluate(sf, board, nodes)
    played = evaluate(sf, board, nodes, move)
    match = best["move"] == played["move"]
    # Constraining the root changes how the budget is spent, even on the same move.
    loss = 0 if match else max(0, min(CAP, best["cp"] - played["cp"]))
    return {
        "side": side,
        "color": "white" if board.turn else "black",
        "ply": board.ply(),
        "stage": stage,
        "fen": board.fen(),
        "best": best,
        "played": played,
        "match": match,
        "loss_cp": loss,
    }


def replay_path(test_id, game):
    return RUNS / "replays" / f"{test_id}-{game}.json"


def judge_game(sf, test_id, match, number, nodes):
    path = replay_path(test_id, number)
    replay = json.loads(path.read_bytes())
    game = chess.pgn.read_game(io.StringIO(replay["pgn"]))
    if (
        replay["testId"] != test_id
        or replay["gameNumber"] != number
        or not game
        or game.errors
        or game.headers["Result"] == "*"
    ):
        raise ValueError(f"Invalid or unfinished replay {path}")
    labels = match["results"]
    opening = game.headers["Opening"]
    roles = SIDES if number % 2 else SIDES[::-1]
    if opening != match["openings"][(number - 1) // 2] or [
        game.headers[c] for c in ("White", "Black")
    ] != [labels[s] for s in roles]:
        raise ValueError(f"Opening or labels changed in {path}")
    moves = list(game.mainline_moves())
    board = game.board()
    eligible = {s: [] for s in SIDES}
    for i, move in enumerate(moves[:-1]):
        color = int(not board.turn)
        report = replay["frames"][i]["engines"][color]
        # Book plies have no reading. The opponent's last reading is carried forward.
        if (
            report
            and report.get("ply") == board.ply()
            and not board.is_game_over()
            and board.legal_moves.count() > 1
        ):
            eligible[roles[color]].append(i)
        board.push(move)
    chosen = {
        i: (role, stage)
        for color, role in enumerate(roles)
        for i, stage in sample(eligible[role], opening, color)
    }
    board = game.board()
    samples = []
    for i, move in enumerate(moves):
        if i in chosen:
            role, stage = chosen[i]
            samples.append(decision(sf, board, move, role, stage, nodes))
        board.push(move)
    return {
        "game": number,
        "opening": opening,
        "eligible": {s: len(eligible[s]) for s in SIDES},
        "samples": samples,
    }


def interval(clusters):
    if len(clusters) < 2:
        return None
    totals = [(sum(losses), len(losses)) for losses in clusters.values()]
    rng = random.Random(81)
    draws = []
    for _ in range(2000):
        sample = rng.choices(totals, k=len(totals))
        sums, counts = zip(*sample)
        draws.append(sum(sums) / sum(counts))
    quantiles = statistics.quantiles(draws, n=40, method="inclusive")
    return [round(quantiles[k], 4) for k in (0, -1)]


def metrics(rows, side, label):
    clusters = defaultdict(list)
    moves = []
    for game in rows:
        for move in game["samples"]:
            if move["side"] == side:
                moves.append(move)
                clusters[game["opening"]].append(move["loss_cp"])
    losses = [m["loss_cp"] for m in moves]
    n = len(moves)

    def pct(flags):
        return round(100 * sum(flags) / n, 4) if n else None

    return {
        "side": side,
        "label": label,
        "n": n,
        "clusters": len(clusters),
        "early_n": sum(m["stage"] == "early" for m in moves),
        "late_n": sum(m["stage"] == "late" for m in moves),
        "eligible": sum(g["eligible"][side] for g in rows),
        "acpl": round(statistics.mean(losses), 4) if n else None,
        "median_cp": statistics.median(losses) if n else None,
        **{
            f"ge{limit}_pct": pct(v >= limit for v in losses)
            for limit in (50, 100, 200)
        },
        "best_pct": pct(m["match"] for m in moves),
        "ci95_cp": interval(clusters),
    }


def process_test(test_id, args, method):
    source = RUNS / f"match-{test_id}.json"
    match = json.loads(source.read_bytes())
    results = match.get("results") or {}
    games = match["config"]["games"]
    if (
        results.get("id") != test_id
        or results.get("error")
        or results.get("games") != games
        or len(match["openings"]) * 2 != games
    ):
        raise ValueError(f"Test {test_id} requires a completed paired match")
    replay_hashes = [hash_file(replay_path(test_id, i)) for i in range(1, games + 1)]
    fingerprint = {
        "method": method,
        "match_sha256": hash_file(source),
        "replays_sha256": hashlib.sha256("".join(replay_hashes).encode()).hexdigest(),
    }
    path = args.out / f"{test_id}.json"
    saved = json.loads(path.read_bytes()) if path.exists() else {}
    if saved and saved["inputs"] != fingerprint:
        raise ValueError(
            f"Inputs changed for {path}. Choose a different --out directory."
        )
    rows = saved.get("records", [])
    if [row["game"] for row in rows] != list(range(1, len(rows) + 1)) or len(
        rows
    ) > games:
        raise ValueError(f"Invalid checkpoint {path}")
    if len(rows) < games:
        started = time.monotonic()
        resumed = len(rows)
        with ExitStack() as stack:
            judges = SimpleQueue()
            for _ in range(args.jobs):
                sf = stack.enter_context(
                    chess.engine.SimpleEngine.popen_uci(
                        str(STOCKFISH),
                        cwd=str(STOCKFISH.parent),
                        timeout=60,
                    )
                )
                if sf.id["name"] != method["judge"]:
                    raise ValueError(f"Unexpected judge {sf.id}")
                sf.configure(OPTIONS)
                sf.ping()
                judges.put(sf)

            def work(number):
                sf = judges.get()
                try:
                    return judge_game(sf, test_id, match, number, args.nodes)
                finally:
                    judges.put(sf)

            pool = stack.enter_context(ThreadPoolExecutor(max_workers=args.jobs))
            for first in range(resumed + 1, games + 1, 10):
                rows.extend(pool.map(work, range(first, min(games + 1, first + 10))))
                write(path, {"inputs": fingerprint, "complete": False, "records": rows})
                elapsed = time.monotonic() - started
                print(
                    f"Test {test_id}: {len(rows)}/{games} games, "
                    f"{elapsed / (len(rows) - resumed):.2f} s/game",
                    flush=True,
                )
    summary = {
        "test_id": test_id,
        "games": games,
        "tc": match["config"]["tc"],
        "base_tc": match["config"].get("base_tc", match["config"]["tc"]),
        **{s: metrics(rows, s, results[s]) for s in SIDES},
    }
    if not saved.get("complete"):
        write(
            path, {"inputs": fingerprint, "complete": True, **summary, "records": rows}
        )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "tests", nargs="+", help="OpenBench IDs or inclusive ranges such as 51-53"
    )
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--nodes", type=int, default=20000)
    parser.add_argument("--out", type=Path, default=RUNS / "acpl")
    args = parser.parse_args()
    if args.nodes <= 0:
        parser.error("--nodes must be positive")
    ids = {}
    for spec in args.tests:
        first, sep, last = spec.partition("-")
        if not first.isdecimal() or (sep and not last.isdecimal()):
            parser.error(f"Invalid test ID or range {spec}")
        a, b = int(first), int(last if sep else first)
        if not 1 <= a <= b:
            parser.error(f"Invalid test ID or range {spec}")
        ids.update(dict.fromkeys(range(a, b + 1)))
    method = {
        "version": 1,
        "judge": "Stockfish 19",
        "judge_sha256": hash_file(STOCKFISH),
        "options": OPTIONS,
        "nodes": args.nodes,
        "cap_cp": CAP,
        "python_chess": chess.__version__,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "summary.json"
    summary = json.loads(target.read_bytes()) if target.exists() else {}
    for test_id in ids:
        result = process_test(test_id, args, method)
        summary[str(test_id)] = {**result, "method": method}
        write(target, summary)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
