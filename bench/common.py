"""Cold, single-player common-position diagnostic. No games or submissions.

Run from the project root with .venv/Scripts/python bench/common.py. This resumes
an incomplete runs/common.json and re-renders the Markdown if already complete.
Archive the JSON before measuring another set of builds or runtime settings.
"""

import argparse
import hashlib
import json
import os
import re
import statistics
import time
from collections import Counter
from contextlib import ExitStack
from itertools import islice
from types import SimpleNamespace

import chess
import chess.engine

from acpl import CAP, OPTIONS as JUDGE_OPTIONS, STOCKFISH, evaluate, hash_file, write
from championship import CANDIDATE, FIELD, LOCAL, OPTIONS, ROOT
from run import report, start_external

OUTPUT = ROOT / "runs/common.json"
MS, NODES, HASH = 20, 60000, 16
QUOTAS = {"early": 6, "middlegame": 12, "endgame": 6}  # per side
BOOKS = ["combined", "field50", "final50"]
SEED = "common-boards-v1"
ANNOTATION = re.compile(r"(\d+)\.(\.\.)?\s+(\S+?)[?!]*\s*\{\s*\[%eval ([^]]+)\]")
PLAYERS = {CANDIDATE: ("flex6", "foresight"), **LOCAL}


def order(item):
    return hashlib.sha256(f"{SEED}|{item}".encode()).digest()


def sample():
    excluded, seen = set(), set()
    for name in BOOKS:
        for line in (ROOT / f"bench/{name}.txt").read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("H"):
                excluded.add(int(line.split()[0][1:]))
                board = chess.Board()
                for san in line.split("|")[1].split():
                    board.push_san(san)
                seen.add(tuple(board.fen().split()[:4]))
    with (ROOT / "data/lines.txt").open(encoding="utf8") as handle:
        lines = list(islice(handle, 2000))
    if len(lines) != 2000:
        raise ValueError("Validation slice incomplete")
    counts = Counter()
    rows = []
    for source in sorted(set(range(1, 2001)) - excluded, key=order):
        b = chess.Board()
        options = []
        for number, black, san, raw in ANNOTATION.findall(lines[source-1]):
            if b.fullmove_number != int(number) or b.turn == bool(black):
                break  # Never cross missing annotations.
            try:
                b.push_san(san)
            except ValueError:
                break
            ply = b.ply()
            pieces = b.occupied.bit_count()
            if pieces <= 12:
                phase = "endgame"
            elif 10 <= ply <= 19:
                phase = "early"
            elif 24 <= ply <= 60 and pieces >= 16:
                phase = "middlegame"
            else:
                continue
            if counts[phase, b.turn] >= QUOTAS[phase] or "#" in raw or not abs(float(raw)) <= 1.5:
                continue
            if b.is_game_over() or b.is_repetition(3) or b.is_fifty_moves() or b.legal_moves.count() < 2:
                continue
            fen = b.fen()
            key = tuple(fen.split()[:4])
            if key in seen:
                continue
            options.append((order(f"{source}|{ply}"), key, b.turn, dict(
                source=f"H{source:04}", ply=ply, fen=fen, phase=phase, pieces=pieces,
                side="white" if b.turn else "black", annotation=float(raw),
                choices={}, played={}, **({"history":[m.uci() for m in b.move_stack]}
                                           if os.environ.get("JEPAFISH_STUDY") == "million" else {}))))
        if options:
            _, key, turn, row = min(options)
            seen.add(key)
            counts[row["phase"], turn] += 1
            rows.append(row)
        if len(rows) == 2 * sum(QUOTAS.values()):
            break
    if any(counts[k, c] != n for k, n in QUOTAS.items() for c in chess.COLORS):
        raise ValueError(f"Position quota failed: {counts}")
    return rows, hashlib.sha256("\n".join(lines).encode()).hexdigest()


def play(name, rows):
    external = name in FIELD
    hashes = {}
    picks = []
    with ExitStack() as stack:
        if external:
            args = SimpleNamespace(base_engine=ROOT / ".rivals" / FIELD[name],
                                   base_option=OPTIONS.get(name, []), hash=HASH,
                                   movetime=MS, depth=None)
            uci = start_external(args, stack, hashes)
            config = args.base_config
        else:
            net, mode = PLAYERS[name]
            path = ROOT / f"models/{net}.nnue"
            exe = ROOT / "engine/jepa.exe"
            hashes["engine"] = hash_file(exe)
            for asset in [path, path.with_suffix(".nnue.pred"), path.with_suffix(".nnue.add")]:
                if asset.is_file():
                    hashes[asset.name] = hash_file(asset)
            config = {"Model": str(path), "Mode": mode}
            uci = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(exe), cwd=str(ROOT)))
            for key, value in [("Threads", 1), ("Hash", HASH)]:
                if key in uci.options:
                    config[key] = value
            uci.configure(config)
            uci.ping()
            uci.play(chess.Board(), chess.engine.Limit(nodes=1000))
        stack.callback(uci.quit)
        for row in rows:
            if "history" in row:
                board = chess.Board()
                for move in row["history"]:
                    board.push_uci(move)
                if board.fen() != row["fen"]:
                    raise RuntimeError("Source history does not reach the shared board")
            else:
                board = chess.Board(row["fen"])
            result = uci.play(board, chess.engine.Limit(time=MS/1000), game=object(),
                              info=chess.engine.INFO_ALL)
            info = report(board, result.move, result.info, external)
            if not external and info["mode"] != mode:
                raise RuntimeError(f"Unexpected mode for {name}")
            picks.append(dict(move=result.move.uci(), time_ms=info.get("timeMs"),
                              depth=info.get("depth"), nodes=info.get("nodes")))
        ident = uci.id
    for r, pick in zip(rows, picks, strict=True):
        r["choices"][name] = pick
    return {"options": config, "uci": ident, "sha256": hashes}


def judge(state):
    rows = state["positions"]
    with chess.engine.SimpleEngine.popen_uci(str(STOCKFISH), cwd=str(STOCKFISH.parent),
                                             timeout=60) as sf:
        if sf.id["name"] != "Stockfish 19":
            raise RuntimeError(sf.id)
        sf.configure(JUDGE_OPTIONS)
        sf.ping()
        for index, row in enumerate(rows, 1):
            board = chess.Board(row["fen"])
            if "best" not in row:
                row["best"] = evaluate(sf, board, NODES)
            best = row["best"]
            for choice in row["choices"].values():
                move = choice["move"]
                if move not in row["played"]:
                    row["played"][move] = evaluate(sf, board, NODES, chess.Move.from_uci(move))
                choice["match"] = move == best["move"]
                choice["loss_cp"] = 0 if choice["match"] else max(
                    0, min(CAP, best["cp"] - row["played"][move]["cp"]))
            if index % 4 == 0:
                write(OUTPUT, state)
                print(f"Judged {index}/{len(rows)}", flush=True)
        sf.quit()


def metrics(picks):
    losses = [x["loss_cp"] for x in picks]
    n = len(losses)
    matches = sum(x["match"] for x in picks)
    missed = sum(loss >= 100 for loss in losses)
    return dict(n=n, acpl=round(statistics.mean(losses), 4), median_cp=statistics.median(losses),
                best_n=matches, best_pct=round(matches*100/n, 4), ge100_n=missed,
                ge100_pct=round(missed*100/n, 4))


def verify(state):
    rows = state["positions"]
    expected = set(PLAYERS) | set(FIELD)
    if set(state["engines"]) != expected or len({r["source"] for r in rows}) != len(rows):
        raise ValueError("Duplicate source or missing player")
    for row in rows:
        choices, played = row["choices"], row["played"]
        board = chess.Board(row["fen"])
        legal = {move.uci() for move in board.legal_moves}
        if set(choices) != expected or set(played) != {item["move"] for item in choices.values()}:
            raise ValueError("Incomplete sample")
        best = row["best"]
        if best["move"] not in legal or not set(played) <= legal:
            raise ValueError("Illegal move in saved sample")
        for pick in choices.values():
            move = pick["move"]
            match = move == best["move"]
            loss = 0 if match else min(CAP, max(0, best["cp"] - played[move]["cp"]))
            if played[move]["move"] != move or pick["loss_cp"] != loss or pick["match"] != match:
                raise ValueError("Inconsistent reference loss")


def main():
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    began = time.monotonic()
    rows, lines_hash = sample()
    method = dict(seed=SEED, source_sha256=lines_hash, ms=MS, nodes=NODES, judge="Stockfish 19",
                  judge_sha256=hash_file(STOCKFISH), options=JUDGE_OPTIONS,
                  books={k: hash_file(ROOT / f"bench/{k}.txt") for k in BOOKS},
                  cap_cp=CAP, python_chess=chess.__version__)
    if "history" in rows[0]:
        method["history"] = "All players receive the played moves up to each sample. Judge evaluates FEN."
    state = dict(complete=False, method=method, positions=rows, engines={})
    if OUTPUT.exists():
        previous = json.loads(OUTPUT.read_bytes())
        keys = ("fen", "ply", "source", "side", "phase", "pieces", "annotation")
        def sources(batch):
            return [tuple(r[k] for k in keys) for r in batch]

        if previous["method"] != method or sources(previous["positions"]) != sources(rows):
            raise ValueError("Common-position inputs changed. Archive earlier runs/common.json first.")
        state = previous
        rows = state["positions"]
    names = [*PLAYERS, *FIELD]
    for name in names:
        if name not in state["engines"]:
            print(f"{time.monotonic()-began:.1f}s  {name}", flush=True)
            state["engines"][name] = play(name, rows)
            write(OUTPUT, state)
    if not state["complete"]:
        judge(state)
    verify(state)
    for name in names:
        engine = state["engines"][name]
        engine.update(metrics([r["choices"][name] for r in rows]))
        engine["phases"] = {phase: metrics([r["choices"][name] for r in rows if r["phase"] == phase])
                            for phase in QUOTAS}
    state["complete"] = True
    write(OUTPUT, state)
    markdown(state)
    print(f"Finished in {time.monotonic()-began:.1f} s", flush=True)


def markdown(state):
    engines = state["engines"]
    positions = state["positions"]
    candidate = engines[CANDIDATE]
    n = len(positions)
    unique = sum(len(row["played"]) for row in positions)

    def median_ms(name):
        times = [r["choices"][name]["time_ms"] for r in positions]
        return statistics.median(t for t in times if t is not None)

    lines = [
        "# Common-position move quality",
        "",
        f"**{CANDIDATE}** averaged **{candidate['acpl']:.2f} centipawns lost** on {n} positions. "
        f"It matched Stockfish 19 on {candidate['best_n']} boards and lost at least one pawn "
        f"of evaluated value on {candidate['ge100_n']}. Each of the {len(engines)} players chose "
        "a move from exactly the same boards.",
        "",
        "Lower average centipawn loss (ACPL) is better. The three columns on the right show "
        "ACPL by phase. Best counts exact matches with the judge's first choice. Other moves "
        "can also have zero loss. The ≥100 column counts choices costing at least 100 centipawns.",
        "",
        "| Player | Boards | ACPL | Best | ≥100 | Early (12) | Middle (24) | End (12) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, item in sorted(engines.items(), key=lambda pair: (pair[1]["acpl"], pair[0])):
        label = f"**{name}**" if name == CANDIDATE else name
        phases = " | ".join(f"{item['phases'][k]['acpl']:.2f}" for k in QUOTAS)
        lines.append(f"| {label} | {item['n']} | {item['acpl']:.2f} | "
                     f"{item['best_n']} ({item['best_pct']:.1f}%) | "
                     f"{item['ge100_n']} ({item['ge100_pct']:.1f}%) | {phases} |")
    lines += [
        "",
        "## How the boards were selected",
        "",
        "The sample uses one board per source game from the first 2,000 validation games in "
        "`data/lines.txt`. It excludes the source IDs and final book positions from `combined.txt`, "
        "`field50.txt` and `final50.txt`. A seeded SHA-256 ordering selects games and eligible plies "
        "before any engine searches. A repeated opening could still occur elsewhere in the training data.",
        "",
        "Each phase is split evenly between White and Black to move. Early positions follow 10–19 plies. "
        "Middlegames follow 24–60 plies with at least 16 pieces. Endgames contain at most 12 pieces, "
        "including kings. Each position offers at least two legal moves and has an original PGN "
        "evaluation within ±1.50 pawns. This filter uses the source annotation, which can disagree "
        "with the independent search. Players receive only the FEN.",
        "",
        "## Search and scoring",
        "",
        f"Each player received a fresh UCI game and a {MS} ms move request per board, one player "
        f"at a time. Settings match [the championship](bench/championship.py), including one thread "
        f"and {HASH} MiB of hash where supported. Some policies ignore time limits. ChessJEPA Difference "
        "uses the GPU. Wall time and search depth can vary with system load during the tournament. "
        f"Median reported times were {median_ms(CANDIDATE):g} ms for the candidate, "
        f"{median_ms('Stockfish 19'):g} ms for Stockfish 19, "
        f"{median_ms('TinyPawn Goliath'):g} ms for TinyPawn Goliath and "
        f"{median_ms('ChessJEPA Difference'):g} ms for ChessJEPA Difference.",
        "",
        f"Stockfish 19 used one thread and {NODES:,} nodes per search. The judge searched each board "
        f"freely, then with each distinct submitted move forced at the root. Across {len(engines)*n:,} "
        f"decisions that required {n} unrestricted and {unique} forced searches. Every judge search "
        "started a fresh game to clear the transposition table. Identical choices on the same board "
        "share one forced result.",
        "",
        "Following [the replay scoring method](bench/acpl.py), scores use the mover's point of view "
        "and are clipped to ±1,000 cp, including mates. Matching the reference move costs zero. "
        "For other moves, loss is the unrestricted score minus the forced score, clipped to 0–1,000 cp.",
        "",
        "**Limitations.** Stockfish 19 judges its own moves and can favor engines with similar evaluation "
        "and search. A forced search can concentrate its budget and score above the unrestricted search. "
        "One decision per board leaves timing noise and a few large errors can shift the mean substantially. "
        "This diagnostic cannot determine Elo or resolve small strength differences. The OpenBench games "
        "measure the separate question of how well each engine converts decisions into results.",
        "",
        "[Download the games and shared-board measurements](Championship-Games.zip) "
        "· [Sampling and scoring code](bench/common.py)",
        "",
    ]
    (ROOT / "COMMON.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expanded", action="store_true", help="Evaluate both expanded networks against the field")
    if parser.parse_args().expanded:
        from expanded import FISH as CANDIDATE, PLAYERS, STUDY
        OUTPUT = ROOT / f"runs/{STUDY}-common.json"
    main()
