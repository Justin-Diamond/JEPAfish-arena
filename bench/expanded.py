"""Play the larger models on a matched field and a separate head-to-head book."""

import argparse
import hashlib
from functools import lru_cache
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from championship import FIELD, GPT, LADDER, OPTIONS, ROOT

FISH = "JEPAfish"
CONTROL = "Benchmark NNUE"
PLAYERS = {FISH: ("large-fish", "foresight"), CONTROL: ("large-baseline", "tuned")}
STUDY = os.getenv("JEPAFISH_STUDY", "expanded")
if STUDY == "million":
    PLAYERS = {FISH: ("JEPAfish-v1", "foresight"), CONTROL: ("million-baseline", "tuned")}
elif STUDY != "expanded":
    raise ValueError("Unknown JEPAFISH_STUDY")
GPU = "ChessJEPA Difference"
RUNS = ROOT / "runs"
LOGS = RUNS / STUDY
OUT = RUNS / (STUDY + "-judge")
ROUND = RUNS / "round-robin"
RIVALS = tuple(combinations(FIELD, 2))


def read_manifest(path):
    # Windows can briefly lock a manifest while the match worker replaces it.
    for attempt in range(8):
        try:
            return json.loads(path.read_bytes())
        except (PermissionError, FileNotFoundError):
            if attempt == 7:
                raise
            time.sleep(.08 * (attempt + 1))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@lru_cache(maxsize=None)
def rival_digest(path, size, mtime):
    return digest(path)


def fingerprint(path):
    stat = path.stat()
    return rival_digest(path, stat.st_size, stat.st_mtime_ns)


def validate_rival(m):
    cfg, sha, result = m["config"], m["sha256"], m["results"]
    test = result["id"]
    if not (cfg["book"] == "final50.txt" and cfg["seed"] == 701
            and cfg["hash"] == 16 and cfg["no_adjudication"] and cfg["max_plies"] == 300
            and cfg["movetime"] == 20 and cfg["base_tc"] == cfg["tc"] == result["tc"] == "MT=20"
            and cfg["games"] == result["games"] == 100 and len(m["pairs"]) == len(m["openings"]) == 50
            and sha["book"] == fingerprint(ROOT / "bench/final50.txt")):
        raise ValueError(f"Mismatched round-robin controls in #{test}")
    for side in ("dev", "base"):
        label = cfg[side + "_label"]
        path = ROOT / ".rivals" / FIELD[label]
        if not (cfg[side + "_engine"] == path.name and cfg[side + "_mode"] == "external"
                and cfg[side + "_option"] == OPTIONS.get(label, [])
                and sha[side] == fingerprint(path) and result[side] == label):
            raise ValueError(f"Changed opponent {label} in #{test}")


def rival_matches():
    """Completed external-only tests in OpenBench ID order, across both stages."""
    seen = set()
    for path in sorted(RUNS.glob("match-*.json"), key=lambda p: int(p.stem.split("-")[1])):
        m = read_manifest(path)
        cfg, r = m["config"], m.get("results")
        pair = cfg["dev_label"], cfg["base_label"]
        if pair not in RIVALS or not cfg.get("dev_engine") or not cfg.get("base_engine"):
            continue
        if not r or r["error"] or r["games"] != 100 or cfg["book"] != "final50.txt":
            continue
        validate_rival(m)
        if pair in seen:
            raise ValueError(f"Duplicate external pairing: {pair}")
        seen.add(pair)
        yield r["id"], m


def run_rivals(gpu, jobs, warmup, gpt_only=False):
    ROUND.mkdir(exist_ok=True)
    completed = {(m["results"]["dev"], m["results"]["base"]): n for n, m in rival_matches()}
    start = time.monotonic()
    for index, (dev, base) in enumerate(RIVALS, 1):
        if gpt_only and GPT not in (dev, base):
            continue
        if (GPU in (dev, base)) != gpu:
            continue
        if (dev, base) in completed:
            print("Cached", completed[dev, base], dev, base, flush=True)
            continue
        if not gpu:
            while (ROUND / "pause").exists():
                time.sleep(8)
        parallel = 1 if gpu else min(6, jobs) if time.monotonic()-start < warmup else jobs
        # Under heavy contention Smallbrain can return 0000 before finding a
        # legal move. Keep its time control intact and schedule fewer pairs.
        if "Smallbrain 7" in (dev, base):
            parallel = min(parallel, 6)
        print(f"[{index}/{len(RIVALS)}] {dev} vs {base} ({parallel} workers)", flush=True)
        command = [sys.executable, "-u", "bench/run.py", "--book", "bench/final50.txt",
                   "--games", "100", "--seed", "701", "--jobs", str(parallel), "--hash", "16",
                   "--max-plies", "300", "--no-feed", "--no-adjudication", "--movetime", "20"]
        for side, name in (("dev",dev),("base",base)):
            command += [f"--{side}-label", name, f"--{side}-engine", ".rivals/" + FIELD[name]]
            for option in OPTIONS.get(name, []):
                command += [f"--{side}-option", option]
        path = ROUND / f"{index:03}-{dev}-vs-{base}.log"
        env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        with path.open("w", encoding="utf8") as stream:
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
        lines = path.read_text(encoding="utf8").splitlines()
        if result.returncode or not lines or not lines[-1].startswith("{"):
            raise RuntimeError((dev, base, lines[-6:]))
        report = json.loads(lines[-1])
        if report["games"] != 100 or report["error"]:
            raise RuntimeError(report)
        validate_rival(json.loads((RUNS / f"match-{report['id']}.json").read_bytes()))
        print(lines[-1], flush=True)


def matches():
    for path in sorted(RUNS.glob("match-*.json"), key=lambda p: int(p.stem.split("-")[1])):
        m = read_manifest(path)
        c, result = m["config"], m.get("results")
        name = c["dev_label"]
        if name not in PLAYERS or c["dev_model"] != PLAYERS[name][0] + ".nnue":
            continue
        if result and not result["error"] and result["games"] == 100 and c["tc"] == "MT=20":
            yield result["id"], m


def launch(dev, base, jobs):
    devnet, mode = PLAYERS[dev]
    model = ROOT / "models" / (devnet + ".nnue")
    if not model.is_file():
        raise FileNotFoundError(model)
    book = "retest100.txt" if base == CONTROL else "final50.txt"
    seed = 903 if base == CONTROL else 701
    for num, m in matches():
        cfg = m["config"]
        if cfg["dev_label"] == dev and cfg["base_label"] == base:
            sha = m["sha256"]
            assert sha["engine"] == digest(ROOT / "engine/jepa.exe")
            assert cfg["dev_mode"] == mode and sha["dev"] == digest(model)
            if dev == FISH:
                assert sha["dev_pred"] == digest(Path(str(model) + ".pred"))
            assert sha["book"] == digest(ROOT / "bench" / book) and cfg["seed"] == seed
            print("Cached", num, dev, base, flush=True)
            return
    command = [
        sys.executable, "-u", "bench/run.py", "--dev-label", dev,
        "--dev-model", str(model), "--dev-mode", mode, "--base-label", base,
        "--book", "bench/" + book, "--games", "100", "--seed", str(seed),
        "--jobs", str(jobs), "--max-plies", "300", "--no-feed", "--no-adjudication",
        "--movetime", "20",
    ]
    if base == CONTROL:
        command.extend(["--base-model", "models/" + PLAYERS[CONTROL][0] + ".nnue", "--base-mode", "tuned"])
    else:
        opponent = "Stockfish 19" if base in LADDER else base
        command.extend(["--base-engine", ".rivals/" + FIELD[opponent]])
        options = (["UCI_LimitStrength=true", f"UCI_Elo={LADDER[base]}"]
                   if base in LADDER else OPTIONS.get(base, []))
        for option in options:
            command.extend(["--base-option", option])
    LOGS.mkdir(exist_ok=True)
    path = LOGS / f"{devnet}-{base}.log"
    print("Playing", dev, base, flush=True)
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    with path.open("w", encoding="utf8") as stream:
        result = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
    lines = path.read_text(encoding="utf8").splitlines()
    if result.returncode or not lines or not lines[-1].startswith("{"):
        raise RuntimeError((base, lines[-6:]))
    print(lines[-1], flush=True)


def judge(watch, jobs, rivals=False, gpt_only=False):
    output = RUNS / "rival-judge" if rivals else OUT
    output.mkdir(exist_ok=True)
    if gpt_only and (not rivals or GPT not in FIELD):
        raise ValueError("Use --gpt-only with rival-judge and the million-game roster")
    count = len(RIVALS) if rivals else len(PLAYERS)*(len(FIELD)+len(LADDER))+1
    if gpt_only:
        count = len(FIELD)-1
    while True:
        ids = [num for num, trial in (rival_matches() if rivals else matches())
               if not gpt_only or GPT in (trial["results"]["dev"],trial["results"]["base"])]
        pending = [num for num in ids if not (output / f"{num}.verified").exists()]
        if not pending:
            if len(ids) >= count or not watch:
                return
            time.sleep(5)
            continue
        for num in pending:
            subprocess.run([sys.executable, "-u", "bench/acpl.py", str(num), "--nodes", "12000",
                            "--jobs", str(jobs), "--out", str(output)], cwd=ROOT, check=True)
            for attempt in range(4):
                probe = subprocess.run([sys.executable, "bench/audit.py", str(num)], cwd=ROOT,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                if probe.returncode == 0:
                    print(probe.stdout.strip(), flush=True)
                    (output / f"{num}.verified").write_text(probe.stdout, encoding="utf8")
                    break
                if attempt == 3:
                    raise RuntimeError(probe.stdout)
                time.sleep(8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("field", "gpu", "judge", "rivals", "rivals-gpu", "rival-judge"))
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--gpt-only", action="store_true", help="Only new language model pairings in rivals stages")
    parser.add_argument("--wait-for-weights", action="store_true")
    parser.add_argument("--warmup", type=int, default=0, help="Seconds to limit external CPU tests to six pairs")
    args = parser.parse_args()
    if args.stage in {"rivals", "rivals-gpu"}:
        run_rivals(args.stage == "rivals-gpu", args.jobs, args.warmup, args.gpt_only)
    elif args.stage in ("judge", "rival-judge"):
        judge(args.watch, args.jobs, args.stage == "rival-judge", args.gpt_only)
    else:
        # Before both models are ready, put the supervised control on the ladder.
        roster = [(CONTROL, name) for name in LADDER]
        roster += [(FISH, CONTROL), *((FISH, name) for name in LADDER)]
        roster += [(player, name) for name in FIELD if name != GPU for player in PLAYERS]
        if args.stage == "gpu":
            roster = [(player, GPU) for player in PLAYERS]
        elif STUDY == "million":
            # Keep both calibrations close together for each strength setting.
            # Alternate which model plays first across adjacent opponents.
            roster = [(FISH, CONTROL)]
            for i, name in enumerate([*LADDER, *(r for r in FIELD if r != GPU)]):
                roster.extend((p, name) for p in (list(PLAYERS)[::1 if i%2 else -1]))
        for player, opponent in roster:
            netpath = ROOT / "models" / (PLAYERS[player][0] + ".nnue")
            if args.wait_for_weights:
                deadline = time.monotonic() + 1800
                while not netpath.exists() or netpath.stat().st_size != 805924:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(netpath)
                    time.sleep(3)
            jobs = 1 if args.stage == "gpu" else args.jobs
            launch(player, opponent, min(jobs, 6) if opponent == "Smallbrain 7" else jobs)
