"""Build paired evaluation books from validation games only.

Run from the project root with .venv/Scripts/python.exe training/holdout.py.
The H number on each line is a 1-based source game ID (lines 1 through 2000).
Source games are disjoint from training games. Common opening positions may
also occur in training; this is not a claim of globally unseen positions.
"""

import argparse
import re
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import chess

ROOT = Path(__file__).resolve().parents[1]
ANNOTATION = re.compile(r"(\S+)\s+\{\s*\[%eval ([^]]+)\]")
QUOTAS = {"e4": 44, "d4": 34, "c4": 10, "Nf3": 8, "b3": 2, "g3": 2}
EXTRA_QUOTAS = {"e4": 100, "d4": 70, "c4": 12, "Nf3": 12, "b3": 4, "g3": 2}
REPLIES = {"e5", "c5", "d5", "Nf6", "e6", "c6", "g6", "d6", "b6", "Nc6", "f5"}
NAMES = {
    "e4 c5": "Sicilian",
    "e4 e5": "Open Game",
    "e4 e6": "French",
    "e4 c6": "Caro-Kann",
    "e4 d5": "Scandinavian",
    "e4 Nf6": "Alekhine",
    "d4 d5": "Queen's Pawn",
    "d4 Nf6": "Indian Game",
    "d4 f5": "Dutch",
    "c4": "English",
    "Nf3": "Knight Opening",
    "g3": "King's Fianchetto",
    "b3": "Larsen",
}


@dataclass(frozen=True)
class Candidate:
    source: int
    moves: tuple
    positions: tuple
    previous: float
    score: float


def key(board):
    return " ".join(board.fen().split()[:4])


def pilot_positions():
    positions = set()
    for line in (
        (ROOT / "bench/openings.txt").read_text(encoding="utf-8-sig").splitlines()
    ):
        if not line.strip() or line.startswith("#"):
            continue
        board = chess.Board()
        for move in line.split("|")[1].split():
            board.push_san(move)
            positions.add(key(board))
    return positions


def candidates():
    excluded = pilot_positions()
    with (ROOT / "data/lines.txt").open(encoding="utf-8") as lines:
        for source, line in enumerate(islice(lines, 2000), 1):
            moves, positions, values = [], [], []
            board = chess.Board()
            for match in islice(ANNOTATION.finditer(line), 16):
                san, raw = match.groups()
                if "?" in san or "#" in raw or abs(float(raw)) > 0.85:
                    break
                san = san.rstrip("!")
                if not moves and san not in QUOTAS:
                    break
                if len(moves) == 1 and san not in REPLIES:
                    break
                try:
                    board.push_san(san)
                except ValueError:
                    break
                moves.append(san)
                positions.append(key(board))
                values.append(float(raw))
                if len(moves) < 10 or max(map(abs, values[-2:])) > 0.30:
                    continue
                if (
                    positions[-1] in excluded
                    or board.is_check()
                    or board.is_game_over()
                ):
                    continue
                if any(
                    len(board.pieces(p, True)) != len(board.pieces(p, False))
                    for p in chess.PIECE_TYPES
                ):
                    continue
                yield Candidate(source, tuple(moves), tuple(positions), *values[-2:])


def select(quotas=QUOTAS, exclude=()):
    pool = list(candidates())
    used_games = {c.source for c in exclude}
    used_positions = {c.positions[-1] for c in exclude}
    used_eighth = {c.positions[7] for c in exclude}
    families, depths = Counter(), Counter()
    result = []
    # Choose half of each first-move quota for each side to move. Spread the
    # selections over common replies, move orders and opening lengths.
    for first, quota in quotas.items():
        for i in range(quota):
            available = (
                c
                for c in pool
                if c.moves[0] == first
                and len(c.moves) % 2 == i % 2
                and c.source not in used_games
                and c.positions[7] not in used_eighth
                and c.positions[-1] not in used_positions
            )

            def priority(c):
                return (
                    families[c.moves[:2]] * 0.10
                    + families[c.moves[:4]] * 0.35
                    + depths[len(c.moves)] * 0.03
                    + abs(c.score)
                    + abs(c.previous)
                    + abs(c.score - c.previous),
                    c.source,
                )

            choice = min(available, key=priority)
            result.append(choice)
            used_positions.add(choice.positions[-1])
            used_games.add(choice.source)
            used_eighth.add(choice.positions[7])
            families[choice.moves[:2]] += 1
            families[choice.moves[:4]] += 1
            depths[len(choice.moves)] += 1
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--extra", action="store_true", help="Write 200 disjoint additional starts"
    )
    args = parser.parse_args()
    result = select()
    path = ROOT / "bench/holdout.txt"
    if args.extra:
        result = select(EXTRA_QUOTAS, exclude=result)
        path = ROOT / "bench/holdout-extra.txt"
    lines = []
    for c in result:
        reply = " ".join(c.moves[:2])
        name = NAMES.get(reply, NAMES.get(c.moves[0], reply))
        lines.append(f"H{c.source:04} {name} | {' '.join(c.moves)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
    print(
        "Starts",
        len(result),
        "White to move",
        sum(len(c.moves) % 2 == 0 for c in result),
    )
    print("Ply counts", Counter(len(c.moves) for c in result))
    print("Distinct first replies", len({c.moves[:2] for c in result}))
    print("Max absolute eval", max(max(abs(c.score), abs(c.previous)) for c in result))


if __name__ == "__main__":
    main()
