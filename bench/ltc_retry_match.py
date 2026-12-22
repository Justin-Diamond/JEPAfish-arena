"""Independent live vs fixed search experiment, excluded from both round robins."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import json
import multiprocessing
import os
from pathlib import Path

import arena_ltc_worker as arena
from ltc_cloud_play import play_pair

LEG = 351
PAIRS = 50
JOBS = 5
RUN = arena.ROOT / "runs/arena-ltc-retry"


def settings():
    args = arena.run.options([
        "--dev-label", "JEPAfish", "--base-label", "Fixed window",
        "--dev-mode", "super", "--base-mode", "fixed",
        "--engine", str(arena.ENGINE),
        "--dev-model", str(arena.MODEL), "--base-model", str(arena.MODEL),
        "--clock", "60+0.6", "--book", str(arena.BOOK), "--hash", "16",
        "--seed", "701", "--max-plies", "300", "--no-adjudication", "--no-feed",
        "--games", str(2 * PAIRS), "--jobs", str(JOBS),
    ])
    args.time_margin_ns = 250_000_000
    return args


def pair(index, out):
    args = settings()
    target = out / f"{LEG}-{index}.json"
    if target.is_file():
        record = json.loads(target.read_bytes())
        if (record["leg"], record["opening"], len(record["games"])) != (LEG, index, 2):
            raise ValueError("Check the saved opening pair")
        return
    opening = arena.run.schedule(args)[index]
    with ExitStack() as cleanup:
        engines, hashes = arena.run.start_players(args, cleanup)
        if hashes["dev"] != hashes["base"] or args.dev_model != args.base_model:
            raise ValueError("The two evaluators do not match")
        play_pair(args, engines, hashes, LEG, index, opening, target)
    print("Completed retry pair", index, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args()
    os.chdir(arena.ROOT)
    arena.verify_core()
    out = RUN / "incoming"
    out.mkdir(exist_ok=True, parents=True)
    print("Local JEPAfish test, 60+0.6, live vs fixed, 50 paired openings", flush=True)
    with ProcessPoolExecutor(max_workers=JOBS, mp_context=multiprocessing.get_context("spawn")) as pool:
        list(pool.map(pair, range(PAIRS), [out] * PAIRS))
    print("Saved all 100 games locally", flush=True)


if __name__ == "__main__":
    main()
