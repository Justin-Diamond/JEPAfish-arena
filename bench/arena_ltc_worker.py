"""One color-balanced OpenBench match from either long-clock field."""
import argparse
import json
import os
import sys
from itertools import combinations

for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[variable] = "1"

import run
from openbench_local import ROOT, digest

OUT = ROOT / "runs/arena-ltc-250"
TC = "60+0.6"
FISH, CONTROL, CAPPED = "JEPAfish", "NNUE Benchmark", "Stockfish 19 (2400)"
NAMES = (FISH, CONTROL, CAPPED, "Smallbrain 7", "Weiss 2", "TinyPawn Goliath",
         "Stockfish 19", "Lc0 0.32.1", "Koivisto 9", "TinyPawn David",
         "Reckless 0.9.0", "Berserk 14", "PlentyChess 8")
FIELD = json.loads((ROOT / "bench/field.json").read_text())
PAIRS = list(combinations(NAMES, 2))
BOOK = ROOT / "bench/final50.txt"
MODEL = ROOT / "models/super384/live.nnue"
NET = "models/million-baseline.nnue"
ENGINE = ROOT / "engine/super384.exe"
BASE = ROOT / "engine/jepa.exe"
FULL = os.environ.get("JEPA_LTC_FULL") == "1"
if FULL:
    import ltc_full_field as extension
    OUT = extension.OUT
    NAMES, PAIRS = extension.schedule(NAMES)


def external(name, side):
    if name == CONTROL:
        exe, opts = BASE, ["Model=../" + NET, "Mode=tuned"]
    else:
        if FULL and name in extension.RIVALS and "LeWM-Chess" not in FIELD:
            from ltc_rivals_extra import additional_field
            FIELD.update(additional_field())
        spec = FIELD["Stockfish 19" if name == CAPPED else name]
        exe, opts = ROOT / ".rivals" / spec["exe"], spec["options"]
        if name == CAPPED:
            opts = ["UCI_LimitStrength=true", "UCI_Elo=2400"]
    flags = [f"--{side}-engine", str(exe)]
    for opt in opts:
        flags.extend([f"--{side}-option", opt])
    return flags


def options(index, jobs):
    a, b = PAIRS[index]
    flags = ["--dev-label", a, "--base-label", b]
    if FULL and index >= extension.OLD_LEGS:
        flags += extension.player_flags((a, b), sys.modules[__name__])
    else:
        if a in (FISH, CONTROL):
            flags += ["--engine", str(ENGINE if a == FISH else BASE),
                      "--dev-model", str(MODEL if a == FISH else ROOT / NET),
                      "--dev-mode", "super" if a == FISH else "tuned"]
        else:
            flags += external(a, "dev")
        flags += external(b, "base")
    opts = run.options(flags + ["--clock", TC, "--hash", "16", "--seed", "701",
                               "--games", "100", "--max-plies", "300", "--no-adjudication",
                               "--book", str(BOOK), "--jobs", str(jobs), "--no-feed"])
    opts.time_margin_ns = 250_000_000
    return opts


def verify_core():
    reference = json.loads((ROOT / "runs/match-632.json").read_text())
    for key, path in dict(engine=ENGINE, dev=MODEL, dev_pred=MODEL.with_suffix(".nnue.pred"),
                          base=BASE, base_Model=ROOT / NET, book=BOOK).items():
        if digest(path) != reference["sha256"][key]:
            raise ValueError(f"Changed input: {path}")
    if [title for title, _ in run.schedule(options(0, 1))] != reference["openings"]:
        raise ValueError("Opening order changed")
    if FULL:
        if "internal" in reference:
            for rel, expected in reference["internal"].items():
                if digest(ROOT / rel) != expected:
                    raise ValueError(f"Changed internal engine input: {rel}")
        else:
            extension.internal_hashes()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("index", type=int, choices=range(len(PAIRS)))
    p.add_argument("--jobs", type=int, default=8, choices=range(1, 11))
    args = p.parse_args()
    os.chdir(ROOT)
    verify_core()
    run.RUNS = OUT
    run.run(options(args.index, args.jobs))
