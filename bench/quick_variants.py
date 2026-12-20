"""Local smoke comparison only. No ratings, database writes or official games."""
import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import chess
import chess.pgn
from speed import ROOT, digest, openings, read, search, send, start

REF = "foresight"
MODES = (REF, "leaf", "jepaonly", "both", "rootleaf")
EXE = ROOT / "engine/jepa-variants.exe"
BOOK = ROOT / "bench/combined.txt"
SEED, HASH_MB, MAX_PLY = 718, 16, 300


def probe(boards, nodes, net):
    # Serial timings with warmed processes, fresh hash per board and rotated order.
    rows = []
    with ExitStack() as stack:
        players = {m: start(stack, EXE, net, m, HASH_MB) for m in MODES}
        for m in MODES:
            search(players[m], chess.Board(), nodes, m)
        for i, (label, board) in enumerate(boards):
            j = i % len(MODES)
            row = {"label": label, "fen": board.fen()}
            for m in MODES[j:] + MODES[:j]:
                row[m] = search(players[m], board, nodes, m, with_report=True)
                report = row[m]["report"]
                expected = board.legal_moves.count() if m in (REF, "both", "rootleaf") else 0
                if report.get("rootForecasts", report["predictions"]) != expected:
                    raise ValueError(f"Incorrect root forecasts in {label}, {m}")
                if m != REF and not (report["leafForecasts"] and
                                     report["predictions"] == expected + report["leafForecasts"] + report["internalForecasts"]):
                    raise ValueError(f"Incorrect forecast counts in {label}, {m}")
                if not 0 < row[m]["nodes"] <= nodes:
                    raise ValueError(f"Invalid node count in {label}, {m}")
            rows.append(row)
    summary = {}
    for m in MODES:
        results = [r[m] for r in rows]
        ms = [s["wall_ns"] / 1e6 for s in results]
        changed = sum(r[m]["bestmove"] != r[REF]["bestmove"] for r in rows)
        depth = statistics.mean(s["depth"] for s in results)
        summary[m] = dict(changed=changed, mean_ms=statistics.mean(ms),
                          median_ms=statistics.median(ms), mean_depth=depth,
                          mean_nodes=statistics.mean(s["nodes"] for s in results),
                          mean_forecasts=statistics.mean(s["report"]["predictions"] for s in results))
        print(f"{m:10}  {changed:2}/{len(rows)} changed  {statistics.mean(ms):7.2f} ms mean"
              f"  {statistics.median(ms):7.2f} ms median  depth {depth:.2f}", flush=True)
    return rows, summary


def play_pair(job):
    mode, (label, initial), limit, net = job
    games = []
    with ExitStack() as stack:
        players = {m: start(stack, EXE, net, m, HASH_MB) for m in (REF, mode)}
        for color in (chess.WHITE, chess.BLACK):
            board = initial.copy()
            moves = [m.uci() for m in board.move_stack]
            stats = {m: dict(moves=0, nodes=0, depth=0, forecasts=0, wall_ns=0) for m in players}
            for proc in players.values():
                send(proc, "ucinewgame")
            # Keep the hash between moves within a game, clear between colors.
            while True:
                outcome = board.outcome()
                if outcome or board.is_repetition(3) or board.is_fifty_moves() or board.ply() >= MAX_PLY:
                    break
                who = mode if board.turn == color else REF
                proc = players[who]
                send(proc, "position startpos moves " + " ".join(moves))
                before = time.perf_counter_ns()
                send(proc, f"go {limit}")
                report = last = None
                while True:
                    line = read(proc)
                    if line.startswith("info depth "):
                        last = line.split()
                    if line.startswith("info string jepa "):
                        report = json.loads(line.removeprefix("info string jepa "))
                    if line.startswith("bestmove "):
                        break
                if not report or not last or report["mode"] != who:
                    raise ValueError(f"Wrong mode during {label}: {who}")
                s = stats[who]
                s["wall_ns"] += time.perf_counter_ns() - before
                s["moves"] += 1
                s["nodes"] += int(last[last.index("nodes")+1])
                s["depth"] += int(last[last.index("depth")+1])
                s["forecasts"] += report["predictions"]
                moves.append(board.push_uci(line.split()[1]).uci())
            reason = (outcome.termination.name if outcome else
                      "REPETITION" if board.is_repetition(3) else
                      "FIFTY_MOVES" if board.is_fifty_moves() else "PLY_CAP")
            points = 0.5 if not outcome or outcome.winner is None else int(outcome.winner == color)
            games.append(dict(mode=mode, opening=label, book_plies=initial.ply(),
                              color=chess.COLOR_NAMES[color], moves=moves, points=points, stats=stats,
                              result=outcome.result() if outcome else "1/2-1/2", reason=reason))
    return games


def export_pgn(output, record):
    """Recheck the paired starts and results before writing a portable game file."""
    config = record["config"]
    limit = f"{config['ms']} ms" if config["ms"] else f"{config['nodes']} nodes"
    seen, starts, games = set(), {}, []
    for i, g in enumerate(record["games"], 1):
        candidate, label, color = g["mode"], g["opening"], g["color"]
        key = candidate, label, color
        assert key not in seen
        seen.add(key)
        prefix = g["moves"][:g["book_plies"]]
        assert starts.setdefault(label, prefix) == prefix
        board = chess.Board()
        for move in g["moves"]:
            board.push_uci(move)
        outcome = board.outcome()
        if outcome:
            assert g["reason"] == outcome.termination.name
            assert g["result"] == outcome.result()
        else:
            assert g["result"] == "1/2-1/2"
            assert {"PLY_CAP": board.ply() == record["max_ply"], "REPETITION": board.is_repetition(3),
                    "FIFTY_MOVES": board.is_fifty_moves()}[g["reason"]]
        assert g["points"] == (0.5 if g["result"] == "1/2-1/2" else
                               int((g["result"] == "1-0") == (color == "white")))
        pgn = chess.pgn.Game.from_board(board)
        pgn.headers.update(Event=f"JEPAfish pilot / {limit}", Site="local", Round=str(i),
                           White="JEPAfish " + (candidate if color == "white" else REF),
                           Black="JEPAfish " + (candidate if color == "black" else REF),
                           Result=g["result"], Opening=label, BookPly=str(len(prefix)),
                           Model=Path(config["model"]).name, Termination=g["reason"])
        games.append(str(pgn))
    assert len(starts)*2 == config["games"]
    assert seen == {(m, l, c) for m in MODES[1:] for l in starts for c in ("white","black")}
    output.with_suffix(".pgn").write_text("\n\n".join(games)+"\n", encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=4000)
    parser.add_argument("--model", default="models/flex6.nnue")
    parser.add_argument("--ms", type=int, default=0, help="Soft UCI movetime for games only")
    parser.add_argument("--boards", type=int, default=40)
    parser.add_argument("--games", type=int, default=8, help="Even number per variant")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    if min(args.nodes, args.boards, args.jobs) <= 0 or args.games < 0 or args.games % 2 or args.ms < 0:
        parser.error("Use positive budgets, boards, jobs and a nonnegative even game count.")
    net = ROOT / args.model
    if not net.exists() and Path(args.model).name == args.model:
        net = ROOT / "models" / args.model
    boards = openings(BOOK, args.boards + args.games // 2, SEED)
    files = (EXE, net, Path(str(net) + ".pred"), BOOK)
    output = ROOT / "runs" / (f"quick-variants-{args.ms}ms.json" if args.ms else "quick-variants.json")
    output.parent.mkdir(exist_ok=True)
    record = dict(reference=REF, config=vars(args), seed=SEED, hash_mb=HASH_MB,
                  max_ply=MAX_PLY, sha256={p.name: digest(p) for p in files})
    limit = f"movetime {args.ms}" if args.ms else f"nodes {args.nodes}"
    print(f"{net.name} vs {REF}. Probe {args.nodes:,} nodes, games {limit}. No rating estimate.", flush=True)
    record["boards"], record["summary"] = probe(boards[:args.boards], args.nodes, net)
    output.write_text(json.dumps(record, indent=2), encoding="utf8")
    if args.games:
        jobs = [(m, b, limit, net) for b in boards[args.boards:] for m in MODES[1:]]
        with ThreadPoolExecutor(args.jobs) as pool:
            games = [game for pair in pool.map(play_pair, jobs) for game in pair]
        record["games"] = games
        for m in MODES[1:]:
            scores = [g["points"] for g in games if g["mode"] == m]
            w, d, l = (scores.count(n) for n in (1, .5, 0))
            caps = sum(g["reason"] == "PLY_CAP" for g in games if g["mode"] == m)
            record["summary"][m].update(wins=w, draws=d, losses=l, capped_draws=caps)
            print(f"{m:10}  {w}-{d}-{l} W-D-L  {caps} capped draws")
        output.write_text(json.dumps(record, indent=2), encoding="utf8")
        export_pgn(output, record)
    print(output)


if __name__ == "__main__":
    main()
