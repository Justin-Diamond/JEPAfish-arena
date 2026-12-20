"""Direct paired matches of a locked candidate on the disjoint field book."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "bench/field.json").read_bytes())
GPT = "ChessDux"
if os.environ.get("JEPAFISH_STUDY") != "million":
    # The earlier studies predate the language model comparison.
    MANIFEST.pop(GPT, None)
FIELD = {name: meta["exe"] for name, meta in MANIFEST.items()}
OPTIONS = {name: meta["options"] for name, meta in MANIFEST.items() if meta["options"]}
LOCAL = {
    "HQ tuned": ("arena", "tuned"),
    "HQ guided": ("arena", "guided"),
    "HQ foresight": ("arena", "foresight"),
    "HQ supervised": ("hq-baseline", "tuned"),
    "HQ fixed6 guided": ("fixed6", "guided"),
    "HQ fixed6 foresight": ("fixed6", "foresight"),
    "HQ flex6 guided": ("flex6", "guided"),
    "HQ flex guided": ("flex", "guided"),
    "HQ flex foresight": ("flex", "foresight"),
    "HQ Heuristic JEPA": ("hq-jepa", "heuristic"),
    "JEPA + handcrafted": ("refined", "heuristic"),
    "JEPA Heuristic": ("jepa", "heuristic"),
    "Baseline + handcrafted": ("baseline", "heuristic"),
    "Baseline NNUE": ("baseline", "plain"),
    "JEPA NNUE": ("jepa", "plain"),
    "Structural JEPA": ("structural", "plain"),
    "Structural only": ("structural-only", "plain"),
    "Structural + handcrafted": ("structural-jepa", "heuristic"),
    "Residual JEPA": ("residual", "plain"),
    "Concepts only": ("concepts", "plain"),
    "JEPA Ordering": ("jepa", "ordering"),
    "JEPA Adaptive": ("jepa", "adaptive"),
    "JEPA Surprise": ("jepa", "surprise"),
    "JEPA Full": ("jepa", "full"),
    "Refined ordering": ("refined", "ordering"),
    "Future concepts": ("joint", "plain"),
    "Frozen JEPA": ("unsup", "plain"),
    "Latent only": ("unsup", "latent"),
    "JEPA one ply": ("jepa", "searchless"),
    "Baseline one ply": ("baseline", "searchless"),
    "Multi-horizon": ("multi", "plain"),
    "Multi + handcrafted": ("multi", "heuristic"),
    "S73 JEPA": ("s73-jepa", "heuristic"),
    "S73 baseline": ("s73-baseline", "heuristic"),
}
LADDER = {f"Stockfish 19 ({level})": level for level in (1900, 2200, 2500, 2800)}
CANDIDATE = "HQ flex6 foresight"
BOOK = "final50.txt"


def launch(name, jobs, games, ms):
    external = name in FIELD or name in LADDER
    key = name.lower().replace(" ", "-").replace("(", "").replace(")", "")
    log = ROOT / "runs" / ("final-" + key + ".log")
    config = [
        "--dev-label",
        CANDIDATE,
        "--dev-model",
        "models/flex6.nnue",
        "--dev-mode",
        "foresight",
        "--base-label",
        name,
        "--book",
        "bench/" + BOOK,
        "--games",
        str(games),
        "--seed",
        "701",
        "--jobs",
        str(jobs),
        "--max-plies",
        "300",
        "--no-feed",
        "--no-adjudication",
        "--movetime",
        str(ms),
    ]
    if external:
        path = FIELD["Stockfish 19"] if name in LADDER else FIELD[name]
        config += ["--base-engine", ".rivals/" + path]
        opts = (
            OPTIONS.get(name, [])
            if name not in LADDER
            else ["UCI_LimitStrength=true", "UCI_Elo=" + str(LADDER[name])]
        )
        for option in opts:
            config += ["--base-option", option]
    else:
        model, mode = LOCAL[name]
        config += ["--base-model", "models/" + model + ".nnue", "--base-mode", mode]
    if log.is_file():
        lines = log.read_text(encoding="utf8").splitlines()
        if lines and lines[-1].startswith("{"):
            record = json.loads(lines[-1])
            if (record["games"], record["tc"], record["error"]) == (games, f"MT={ms}", False):
                print("Cached", record["id"], name, flush=True)
                return True
    print("Starting", name, games, flush=True)
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    with log.open("w", encoding="utf8") as out:
        status = subprocess.run(
            [sys.executable, "-u", "bench/run.py", *config],
            cwd=ROOT,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
    lines = log.read_text(encoding="utf8").splitlines()
    if status.returncode or not lines or not lines[-1].startswith("{"):
        print("FAILED", name, lines[-4:], flush=True)
        return False
    print(lines[-1], flush=True)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["field", "ladder", "local", "all", "jepa"])
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--field-games", type=int, default=100)
    parser.add_argument("--local-games", type=int, default=40)
    parser.add_argument("--ms", type=int, default=20)
    parser.add_argument(
        "--skip-calibration",
        action="store_true",
        help="Skip the matched Stockfish ladder before the field",
    )
    args = parser.parse_args()
    pool = {**LADDER, **FIELD, **LOCAL}
    names = (
        args.only
        or {
            "ladder": LADDER,
            "field": FIELD,
            "local": LOCAL,
            "all": pool,
            "jepa": ["ChessJEPA Difference"],
        }[args.stage]
    )
    if args.stage == "field" and not args.skip_calibration:
        names = list(dict.fromkeys([*LADDER, *names]))
    failures = []
    for name in names:
        if name not in pool:
            raise ValueError(name)
        n = (
            100
            if name
            in {"HQ guided", "HQ tuned", "HQ flex6 guided", "HQ foresight", "HQ fixed6 foresight"}
            else args.local_games
            if name in LOCAL
            else args.field_games
        )
        jobs = 1 if name == "ChessJEPA Difference" else args.jobs
        if not launch(name, jobs, n, args.ms):
            failures.append(name)
    if failures:
        raise SystemExit(f"Failed opponents: {failures}")
