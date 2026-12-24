"""Isolated JEPAminnow Main Arena event. No OpenBench writes or edits to the main field."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import run
from openbench_local import ROOT

MINNOW = ("JEPAminnow", "NNUEminnow")
FIELD = ROOT / "public/arena384/rated-field.json"
DEST = ROOT / "runs/minnow"
BOOK = ROOT / "bench/final50.txt"


def opponents():
    rows = json.loads(FIELD.read_bytes())["rows"]
    names = [row["name"] for row in rows if row["group"] == "External" or row["name"] == "LeWM-Chess"]
    if len(set(names)) != 17 or len(names) != 17 or set(names) & set(MINNOW):
        raise ValueError("Review the Main Arena opponent manifest before adding games")
    return names


def pairings():
    return [MINNOW] + [(a, b) for b in opponents() for a in MINNOW]


def player(name, side):
    if name in MINNOW:
        exe, opts = DEST / name, []
    else:
        import arena_ltc_worker as arena
        if name in ("ChessJEPA Difference", "LeWM-Chess"):
            from ltc_rivals_extra import additional_field
            arena.FIELD.update(additional_field())
        return arena.external(name, side)
    return [f"--{side}-engine", str(exe)]


def options(index):
    a, b = pairings()[index]
    args = run.options(["--dev-label", a, "--base-label", b,
                        *player(a, "dev"), *player(b, "base"),
                        "--clock", "60+0.6", "--hash", "16", "--seed", "701",
                        "--games", "100", "--max-plies", "300", "--no-adjudication",
                        "--book", str(BOOK), "--no-feed"])
    args.time_margin_ns = 250_000_000
    return args


def play(index, start, stop, jobs):
    if not (0 <= index < len(pairings()) and 0 <= start < stop <= 50 and jobs >= 1):
        raise ValueError("Invalid match, opening range or concurrency")
    args = options(index)
    book = run.schedule(args)
    run.RUNS = DEST / "event"
    (run.RUNS / "replays").mkdir(parents=True, exist_ok=True)
    directory = run.RUNS / "games"
    directory.mkdir(exist_ok=True)

    def game(number):
        path = directory / f"{index}-{number//2+1:02}-{number%2}.pgn"
        if path.is_file():
            return
        stats = {s+"_"+k: 0 for s in ("dev","base") for k in
                 ("wall_ns","uci_ms","nodes","moves","depth_sum","depth_count","flags")}
        with ExitStack() as stack:
            engines, _ = run.start_players(args, stack)
            _, pgn = run.play(args, engines, 90000 + index, number + 1, book[number//2], stats)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(pgn+"\n\n", encoding="utf8")
        tmp.replace(path)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(game, range(2*start, 2*stop)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--match", type=int)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--stop", type=int, default=50)
    ap.add_argument("--jobs", type=int, default=1)
    args = ap.parse_args()
    if args.match is None:
        for i, (a, b) in enumerate(pairings()):
            print(i, a, "vs", b)
    else:
        play(args.match, args.start, args.stop, args.jobs)
