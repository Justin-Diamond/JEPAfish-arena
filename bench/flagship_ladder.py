"""Fixed-condition Stockfish ladder for live JEPAfish, separate from the Arena.

    .venv/Scripts/python.exe -B -u bench/flagship_ladder.py 050k 1m
    .venv/Scripts/python.exe -B -u bench/flagship_ladder.py 500k
    .venv/Scripts/python.exe -B bench/flagship_ladder.py --check --final

Runs only explicitly selected stages. A completed match is never repeated.
With no stages, validate and publish available results without playing games.
"""
import argparse
from itertools import combinations
import json
import os
import subprocess
import sys
import time

import dozen_arena as arena
from four_ratings import REPS, SEED, active_draws, check_trial, points, triple
import numpy as np
from strength import fit
from audit import audit

ROOT, LADDER = arena.ROOT, arena.LADDER
OUT = ROOT / "runs/flagship-ladder"
PUBLIC = ROOT / "public/study-data/flagship-ladder.json"
CURVE = PUBLIC.with_name("flagship-curve.json")
ENGINE = "engine/super384.exe"
BOOK = "bench/final50.txt"
SIZE = {"050k": 50000, "500k": 500000, "1m": 1000000}
JOBS = 4


def label(tag):
    return f"JEPAfish ladder ({SIZE[tag]//1000}k)"


def model(tag):
    return OUT / tag / "live.nnue"


def log_path(tag, opponent):
    return OUT / tag / f"{LADDER[opponent]}.log"


def checkpoint(tag):
    curve = arena.read_manifest(CURVE)
    assert curve["parameters"] == 197633 and curve["epochs"] == 10
    return next(p for p in curve["points"] if p["games"] == SIZE[tag])


def stage(tag):
    src = ROOT / ("models/dozen-million" if tag == "1m" else "runs/flagship-curve/" + tag)
    point = checkpoint(tag)
    meta = arena.read_manifest(src / "dozen.json")
    assert meta["training_games"] == SIZE[tag] and meta["horizon"] == 4
    assert meta["explicit_per_side"] == 12 and meta["trainable_evaluator_parameters"] == 148033
    assert meta["training_only_predictor_parameters"] == 49600
    path = model(tag)
    path.parent.mkdir(parents=True, exist_ok=True)
    for source, target, size, key, source_key in [
        ("dozen.nnue", path, 604452, "sha256", "sha256"),
        ("dozen.predictor", path.with_suffix(".nnue.pred"), 198400, "predictorSha256", "predictor_sha256"),
    ]:
        assert arena.digest(src / source) == meta[source_key] == point[key]
        if tag == "1m":
            assert arena.digest("models/super384/" + target.name) == point[key]
        if not target.exists():
            with target.open("xb") as stream:
                stream.write((src / source).read_bytes())
        assert target.stat().st_size == size and arena.digest(target) == point[key]


def play(tag, opponent):
    path = log_path(tag, opponent)
    if path.exists():
        return
    command = [sys.executable, "-B", "-u", "bench/run.py", "--engine", ENGINE,
               "--dev-label", label(tag), "--dev-model", str(model(tag)), "--dev-mode", "super",
               "--base-label", opponent, *arena.rival(opponent), "--book", BOOK,
               "--games", "100", "--seed", str(SEED), "--movetime", "20",
               "--hash", "16", "--jobs", str(JOBS), "--max-plies", "300",
               "--no-adjudication", "--no-feed"]
    print("Playing", label(tag), opponent, time.ctime(), flush=True)
    # Exclusive creation prevents overlapping invocations from duplicating an ID.
    with path.open("x", encoding="utf8") as stream:
        subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=True,
                       env=dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"))


def validate(tag, opponent, verify=False):
    path = log_path(tag, opponent)
    lines = path.read_text(encoding="utf8").splitlines()
    if not lines or not lines[-1].startswith("{"):
        raise RuntimeError(f"Match pending or interrupted, inspect {path}. Refusing to duplicate it.")
    result = json.loads(lines[-1])
    test = result["id"]
    src = ROOT / f"runs/match-{test}.json"
    trial = arena.read_manifest(src)
    c, h = trial["config"], trial["sha256"]
    assert trial["results"] == result and result["dev"] == label(tag) and result["base"] == opponent
    assert c["dev_mode"] == "super" and c["base_mode"] == "external" and c["no_feed"]
    assert c["jobs"] == JOBS and c["movetime"] == 20 and c["book"] == "final50.txt" and c["seed"] == SEED
    assert c["base_option"] == arena.rival(opponent)[3::2]
    assert c["base_config"] == dict(Threads=1, Hash=16, UCI_LimitStrength=True, UCI_Elo=LADDER[opponent])
    assert c["base_uci"]["name"] == "Stockfish 19"
    pt = checkpoint(tag)
    assert h == dict(dev=pt["sha256"], dev_pred=pt["predictorSha256"], **common_hashes())
    assert trial["openings"] == reference()["openings"]
    check_trial(trial, sorted(trial["openings"]))
    # audit() replays each PGN from OpenBench, checks the SQLite results, per-ply
    # forecast use and the applied search windows. Stamp only a successful audit.
    stamp = path.with_suffix(".verified")
    sha = arena.digest(src)
    if not verify and not stamp.exists():
        for n in range(10):
            try:
                audit(test)
                break
            except RuntimeError:
                if n == 9:
                    raise
                time.sleep(3)
        stamp.write_text(sha, encoding="ascii")
    assert stamp.read_text(encoding="ascii") == sha
    if verify:
        audit(test)
    return trial


def reference():
    return arena.checked("1m", next(iter(LADDER)))


def common_hashes():
    hashes = dict(engine=arena.digest(ENGINE), book=arena.digest(BOOK),
                  base=arena.digest(arena.rival(next(iter(LADDER)))[1]))
    # Prior flagship vs unrestricted Stockfish 19. Reuse its binaries, never its scores.
    prior = arena.read_manifest(ROOT / "runs/match-633.json")["sha256"]
    assert all(prior[k] == v for k, v in hashes.items())
    return hashes


def interval(values):
    estimate, lo, hi = triple(values)
    return dict(estimate=estimate, lo=lo, hi=hi)


def build(verify=False):
    draws = active_draws()
    levels = np.array(list(LADDER.values()))
    rows, fits, seen = [], {}, set()
    for tag, size in SIZE.items():
        matches, scores = [], []
        for opponent, level in LADDER.items():
            if not log_path(tag, opponent).exists():
                continue
            match = validate(tag, opponent, verify)
            r = match["results"]
            assert r["id"] not in seen
            seen.add(r["id"])
            pairs = points(match)
            scores.append(pairs)
            matches.append(dict(id=r["id"], level=level, w=r["wins"], d=r["draws"], l=r["losses"],
                                scorePct=interval(draws @ pairs), pointsByOpening=pairs.tolist()))
        if not matches:
            continue
        row = dict(tag=tag, trainingGames=size, name=label(tag), games=len(matches)*100,
                   matches=matches, elo=None, sha256=checkpoint(tag)["sha256"],
                   predictorSha256=checkpoint(tag)["predictorSha256"])
        if len(matches) == len(LADDER):
            totals = draws @ sum(scores)
            fits[tag] = fit(levels, totals, np.full((len(draws), len(levels)), 100))
            row["elo"] = interval(fits[tag])
            row["scorePct"] = interval(totals / len(levels))
            row["bracketed"] = any(scores[i].sum() >= 50 >= scores[j].sum()
                                   for i, j in combinations(range(len(scores)), 2))
        rows.append(row)
    comparisons = [dict(dev=b, base=a, deltaElo=interval(fits[b]-fits[a]))
                   for a, b in combinations(fits, 2)]
    return dict(model="JEPAfish", parameters=197633, complete=len(fits)==len(SIZE),
                games=100*len(seen), levels=levels.tolist(), jobs=JOBS, hashMiB=16,
                movetimeMs=20, maxPlies=300, scoreAdjudication=False, seed=SEED, resamples=REPS,
                sha256=common_hashes(), openings=sorted(reference()["openings"]),
                method="Independent local scale against Stockfish 19 with UCI_LimitStrength. "
                       "Each setting uses 50 openings, playing both colors. A fixed-slope logistic fit uses all four settings. "
                       "95% percentile intervals resample the same opening pairs across levels and stages. "
                       "They exclude uncertainty in strength settings, training seeds and machine load. "
                       "These tests are separate from the Arena standings.",
                rows=rows, comparisons=comparisons)


def publish(check=False, final=False):
    data = build(check)
    if final and not data["complete"]:
        raise RuntimeError("The live JEPAfish ladder is incomplete")
    payload = (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    if check:
        if PUBLIC.read_bytes() != payload:
            raise ValueError("Ladder snapshot mismatch")
    else:
        tmp = PUBLIC.with_suffix(".tmp")
        tmp.write_bytes(payload)
        tmp.replace(PUBLIC)
    print(data["games"], "verified games", [(r["tag"], r["elo"]) for r in data["rows"]],
          data["comparisons"], flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions to verify inputs")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stages", nargs="*", help="050k, 500k, 1m")
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--final", action="store_true")
    args = cli.parse_args()
    if not set(args.stages) <= set(SIZE) or (args.stages and args.check):
        cli.error("Use 050k, 500k or 1m to play, or --check to audit existing results.")
    os.chdir(ROOT)
    for tag in args.stages:
        stage(tag)
    common_hashes()
    for i, opponent in enumerate(LADDER):
        for tag in args.stages[::(-1 if i % 2 else 1)]:
            play(tag, opponent)
            publish()
    publish(args.check, args.final)
