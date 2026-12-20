"""Paired local OpenBench studies. Run from project root, one stage at a time."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINES = {
    "Stockfish 19": "stockfish-sf_19/stockfish-windows-x86-64-universal.exe",
    "Arasan 26.1": "arasan-chess-v26.1/arasanx-64-avx2.exe",
    "Berserk 14": "berserk-14/berserk-14-avx2.exe",
    "Koivisto 9": "koivisto-v9.0/Koivisto_9.0-windows-avx2-pgo.exe",
    "Smallbrain 7": "smallbrain-7.0.0/smallbrain-x86-64-avx2.exe",
    "TinyPawn David": "tinypawn-v1/david.exe",
    "TinyPawn Goliath": "tinypawn-v1/goliath.exe",
}
MODEL = "models/arena.nnue"


def play(args, tag, games, dev, options):
    log = ROOT / "runs" / f"arena-{tag}.log"
    command = [
        sys.executable,
        "-u",
        "bench/run.py",
        "--dev-model",
        MODEL,
        "--dev-label",
        dev,
        "--dev-mode",
        args.mode,
        "--book",
        "bench/combined.txt",
        "--seed",
        "81",
        "--games",
        str(games),
        "--no-adjudication",
        "--max-plies",
        "300",
        "--jobs",
        str(args.jobs),
        "--no-feed",
        *options,
    ]
    print("Starting", tag, games, flush=True)
    with log.open("w", encoding="utf8") as out:
        result = subprocess.run(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, check=False)
    lines = log.read_text(encoding="utf8").splitlines()
    if result.returncode:
        print("\n".join(lines[-16:]), flush=True)
        return False
    print(lines[-1], flush=True)
    return json.loads(lines[-1]).get("games") == games


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stages", nargs="+", choices=["depth", "ladder", "field", "confirm"])
    p.add_argument("--mode", choices=["tuned", "heuristic"], required=True)
    p.add_argument("--jobs", type=int, default=9)
    p.add_argument("--games", type=int, default=100)
    p.add_argument("--movetime", type=int, default=20)
    p.add_argument("--only", nargs="+", help="Limit to the supplied tags")
    args = p.parse_args()
    label = "HQ " + args.mode
    queue = []
    if "depth" in args.stages:
        for d in [3, 4, 5, 6, 7]:
            queue.append(
                (
                    f"d{d}",
                    args.games,
                    f"{label} D{d}",
                    [
                        "--depth",
                        str(d),
                        "--base-depth",
                        str(d - 1),
                        "--base-model",
                        MODEL,
                        "--base-mode",
                        args.mode,
                        "--base-label",
                        f"{label} D{d - 1}",
                    ],
                )
            )
    if "confirm" in args.stages:
        queue.append(
            (
                "confirm",
                args.games,
                label,
                [
                    "--base-model",
                    "models/refined.nnue",
                    "--base-mode",
                    "heuristic",
                    "--base-label",
                    "JEPA + handcrafted",
                    "--movetime",
                    str(args.movetime),
                ],
            )
        )
    if "ladder" in args.stages:
        for elo in [1900, 2200, 1600, 2500, 1320, 2800]:
            queue.append(
                (
                    f"sf{elo}",
                    args.games,
                    label,
                    [
                        "--base-engine",
                        ".rivals/" + ENGINES["Stockfish 19"],
                        "--base-label",
                        f"Stockfish 19 ({elo})",
                        "--base-option",
                        "UCI_LimitStrength=true",
                        "--base-option",
                        f"UCI_Elo={elo}",
                        "--movetime",
                        str(args.movetime),
                    ],
                )
            )
    if "field" in args.stages:
        for opponent, binary in ENGINES.items():
            tag = opponent.lower().replace(" ", "-")
            queue.append(
                (
                    tag,
                    args.games,
                    label,
                    [
                        "--base-engine",
                        ".rivals/" + binary,
                        "--base-label",
                        opponent,
                        "--movetime",
                        str(args.movetime),
                    ],
                )
            )
    failed = []
    for tag, games, dev, options in queue:
        if args.only and tag not in args.only:
            continue
        if not play(args, tag, games, dev, options):
            failed.append(tag)
    if failed:
        raise SystemExit(f"Failed tests {failed}")


if __name__ == "__main__":
    main()
