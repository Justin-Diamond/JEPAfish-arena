"""Paired screens. Each row changes one component unless noted."""

import argparse
import subprocess
import sys

# id, weights, mode, common opponent weights, opponent mode, dev label, base label
ROWS = [
    (
        "heuristic",
        "jepa",
        "heuristic",
        "jepa",
        "plain",
        "JEPA + handcrafted",
        "JEPA NNUE",
    ),
    ("adaptive", "jepa", "adaptive", "jepa", "plain", "JEPA adaptive", "JEPA NNUE"),
    ("ordering", "jepa", "ordering", "jepa", "plain", "JEPA ordering", "JEPA NNUE"),
    ("surprise", "jepa", "surprise", "jepa", "plain", "JEPA surprise", "JEPA NNUE"),
    ("full", "jepa", "full", "jepa", "plain", "JEPA full", "JEPA NNUE"),
    ("joint", "joint", "plain", "jepa", "plain", "JEPA future concepts", "JEPA NNUE"),
    (
        "frozen",
        "unsup",
        "plain",
        "jepa",
        "plain",
        "Frozen JEPA + readouts",
        "JEPA NNUE",
    ),
    (
        "latent",
        "unsup",
        "latent",
        "jepa",
        "searchless",
        "JEPA latent only",
        "JEPA one ply",
    ),
    (
        "intuition",
        "jepa",
        "searchless",
        "baseline",
        "searchless",
        "JEPA one ply",
        "Baseline one ply",
    ),
    (
        "control",
        "baseline",
        "heuristic",
        "baseline",
        "plain",
        "Baseline + handcrafted",
        "Baseline NNUE",
    ),
    (
        "hybrid",
        "jepa",
        "heuristic",
        "baseline",
        "heuristic",
        "JEPA + handcrafted",
        "Baseline + handcrafted",
    ),
]
if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--games", type=int, default=24)
    p.add_argument("--nodes", type=int, default=8000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--only", nargs="+", choices=[row[0] for row in ROWS])
    p.add_argument("--no-feed", action="store_true")
    args = p.parse_args()
    for name, model, mode, opp, other, label, base in ROWS:
        if args.only and name not in args.only:
            continue
        print("Starting", name, flush=True)
        cmd = [
            sys.executable,
            "-u",
            "bench/run.py",
            "--games",
            str(args.games),
            "--nodes",
            str(args.nodes),
            "--seed",
            str(args.seed),
            "--dev-model",
            f"models/{model}.nnue",
            "--dev-mode",
            mode,
            "--dev-label",
            label,
            "--base-model",
            f"models/{opp}.nnue",
            "--base-mode",
            other,
            "--base-label",
            base,
        ]
        if args.no_feed:
            cmd.append("--no-feed")
        subprocess.run(cmd, check=True)
