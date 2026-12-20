"""Fast replacement for prepare.generate. Build once before starting the pool.

    python training/prepare_fast.py --build
    python training/prepare_fast.py --check data/lines.txt --shards 0 47 99

The check runs both implementations in a temporary directory under runs/.
"""

import argparse
import os
import subprocess
import tempfile
import time
from contextlib import chdir
from itertools import islice
from pathlib import Path

import numpy as np

if __package__:
    from . import prepare
else:
    import prepare

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
EXE = RUNS / ("prepare_fast.exe" if os.name == "nt" else "prepare_fast")


def build():
    RUNS.mkdir(exist_ok=True)
    zig = ROOT / "engine/.compiler/ziglang" / ("zig.exe" if os.name == "nt" else "zig")
    subprocess.run([
        str(zig), "c++", "-std=c++17", "-O3", "-march=haswell", "-ffp-contract=off",
        "-DNDEBUG", "-s", "training/prepare_fast.cpp", "-o", str(EXE),
    ], cwd=ROOT, check=True)
    print(EXE)


def annotations(line):
    # Use the exact same SAN and annotation extraction as the reference.
    tokens = []
    for san, raw in prepare.ANNOTATION.findall(line):
        if "#" in raw:
            raw = "-18" if "-" in raw else "18"
        tokens.extend((san, raw.strip()))
    return "\t".join(tokens)


def arrays(lines):
    if not EXE.exists():
        raise FileNotFoundError("Run python training/prepare_fast.py --build first")
    payload = "\n".join(map(annotations, lines)).encode("utf8")
    data = subprocess.run([str(EXE)], input=payload, stdout=subprocess.PIPE, check=True).stdout
    rows, starts = map(int, np.frombuffer(data, "<i4", count=2))
    if not (0 <= starts <= rows and len(data) == 8 + 104 * rows + 4 * starts):
        raise ValueError("Invalid encoder output")
    x = np.frombuffer(data, "<i2", count=rows * 32, offset=8)
    y = np.frombuffer(data, "<f4", count=rows * 10, offset=8 + 64 * rows)
    valid = np.frombuffer(data, "<i4", count=starts, offset=8 + 104 * rows)
    if rows:
        x, y = x.reshape(rows, 32), y.reshape(rows, 10)
    return x, y, valid


def generate(item):
    group, lines = item
    target = Path(f"data/shard{group:03}.npz")
    if target.exists():
        return group, 0
    x, y, valid = arrays(lines)
    tmp = target.with_suffix(".tmp")
    with tmp.open("wb") as f:
        np.savez(f, x=x, y=y, valid=valid)
    tmp.replace(target)
    return group, len(valid)


def compare(path, shards):
    """Verify the actual NPZ array bytes and report end-to-end wall times."""
    with path.open(encoding="utf8") as source, tempfile.TemporaryDirectory(dir=RUNS) as scratch, chdir(scratch):
        Path("data").mkdir()
        offset = 0
        for index in sorted(set(shards)):
            batch = list(islice(source, (index-offset)*500, (index-offset+1)*500))
            offset = index + 1
            if len(batch) != 500:
                raise ValueError(f"Missing batch {index} in {path}")
            start = time.perf_counter()
            _, count = prepare.generate((index * 2, batch))
            mid = time.perf_counter()
            _, actual = generate((index * 2 + 1, batch))
            end = time.perf_counter()
            a = Path(f"data/shard{index * 2:03}.npz")
            b = Path(f"data/shard{index * 2 + 1:03}.npz")
            with np.load(a) as expected, np.load(b) as result:
                if count != actual or expected.files != result.files:
                    raise ValueError(f"{index}: mismatched shard, {count} vs {actual} valid rows")
                for k in expected.files:
                    x, y = expected[k], result[k]
                    if x.dtype != y.dtype or x.shape != y.shape or x.tobytes() != y.tobytes():
                        raise ValueError(f"{index}: {k} differs at {np.argwhere(x != y)[:3]}")
            print(f"{path.name} [{index}] {count} valid, byte-identical arrays, "
                  f"{mid-start:.3f}s -> {end-mid:.3f}s ({(mid-start)/(end-mid):.1f}x)", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--check", nargs="+", type=Path)
    parser.add_argument("--shards", nargs="+", type=int, default=[0, 47, 99])
    args = parser.parse_args()
    if args.build:
        build()
    for path in args.check or []:
        compare(path.resolve(), args.shards)
