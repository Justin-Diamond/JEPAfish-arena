"""Add 702,000 annotated games to the existing 298,000-game training set."""

import argparse
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import time

from expand import annotated
from prepare import generate

ROOT = Path(__file__).resolve().parents[1]
MONTHS = [f"{2016 + m // 12}-{m % 12 + 1:02}" for m in range(9, 24)]


def blocks(first=600):
    for i, month in enumerate(MONTHS):
        if 600 + 100 * i < first:
            continue
        count = 4 if i == 14 else 100
        if all(Path(f"data/shard{600+i*100+k:03}.npz").exists() for k in range(count)):
            continue
        batch = []
        for j, line in enumerate(annotated(month), 1):
            if j > count * 500:
                continue
            batch.append(line)
            if j % 500 == 0:
                yield 600 + i * 100 + j // 500 - 1, batch
                batch = []


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT)
    parser.add_argument("--jobs", type=int, default=5)
    parser.add_argument("--fast", action="store_true", help="Use the verified C++ encoder from prepare_fast.py")
    parser.add_argument("--first", type=int, choices=range(600, 2001, 100), default=600)
    parser.add_argument("--prefetch", action="store_true", help="Cache annotated lines only")
    args = parser.parse_args()
    if not (ROOT / "data/shard599.npz").exists():
        raise SystemExit("Prepare the first 600 shards with expand.py and expand.py --extra")
    args.cache.mkdir(parents=True, exist_ok=True)
    os.chdir(args.cache)
    Path("data").mkdir(exist_ok=True)
    if args.prefetch:
        for _, _ in blocks(args.first):
            pass
        raise SystemExit(0)
    if args.fast:
        from prepare_fast import generate
    if shutil.disk_usage(".").free < 7_000_000_000 and not Path("data/shard600.npz").exists():
        raise SystemExit("Choose a cache with at least 7 GB free")
    start = time.monotonic()
    with mp.Pool(args.jobs) as workers:
        for i, (idx, _) in enumerate(workers.imap_unordered(generate, blocks(args.first)), 1):
            if i % 20 == 0:
                print(i, "batches processed", idx, round(time.monotonic()-start, 1), "seconds", flush=True)
    missing = [s for s in range(args.first, 2004) if not Path(f"data/shard{s:03}.npz").exists()]
    if missing:
        raise RuntimeError(f"Missing {len(missing)} shards")
    print(f"Additional training shards {args.first}–2003 ready.")
