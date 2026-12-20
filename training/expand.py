"""Extend the original training split by two months without altering shards 0–99."""

import argparse
import io
import multiprocessing as mp
import time
from pathlib import Path

import requests
import zstandard
from download import URL
from prepare import generate

MONTHS = ("2016-05", "2016-06")
EXTRA = ("2016-07", "2016-08", "2016-09")


def annotated(month):
    dest = Path(f"data/lines-{month}.txt")
    if dest.exists():
        lines = dest.read_text(encoding="utf8").splitlines()
        if len(lines) != 50000:
            raise ValueError(f"Bad cache for {month}")
        yield from lines
        return
    tmp = dest.with_suffix(".tmp")
    count = 0
    with (
        requests.get(
            URL.replace("2016-04", month), stream=True, timeout=90
        ) as response,
        tmp.open("w", encoding="utf8") as out,
    ):
        response.raise_for_status()
        reader = zstandard.ZstdDecompressor().stream_reader(response.raw)
        for line in io.TextIOWrapper(reader, encoding="utf8", errors="ignore"):
            if line.startswith("1. ") and line.count("[%eval") >= 22:
                out.write(line)
                yield line
                count += 1
                if count == 50000:
                    break
    if count != 50000:
        raise RuntimeError(f"Insufficient games for {month}: {count}")
    tmp.replace(dest)


def blocks(extra=False):
    for k, month in enumerate(EXTRA if extra else MONTHS, 3 if extra else 1):
        batch = []
        for j, line in enumerate(annotated(month), 1):
            batch.append(line)
            if j % 500 == 0:
                yield k * 100 + j // 500 - 1, batch
                batch = []


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extra", action="store_true", help="Append July through September as shards 300–599")
    extra = parser.parse_args().extra
    start = time.perf_counter()
    if not Path("data/shard299.npz" if extra else "data/shard099.npz").is_file():
        raise RuntimeError("Prepare the original shards first.")
    with mp.Pool(7) as pool:
        for i, (shard, n) in enumerate(pool.imap_unordered(generate, blocks(extra)), 1):
            if i % 10 == 0:
                print(
                    f"{i}/{300 if extra else 200} shards in {time.perf_counter() - start:.1f}s", flush=True
                )
