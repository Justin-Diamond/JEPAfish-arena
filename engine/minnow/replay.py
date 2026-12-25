"""Save independent 6-ply Arena analysis for both 1,800-game fields."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gzip
import json
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parents[1] / "public"


def inputs(name):
    text = gzip.decompress((PUBLIC / name / "games.pgn.gz").read_bytes()).decode()
    rows = []
    rounds = {}
    for pgn in text.strip().split("[Event ")[1:]:
        side = next((i for i, key in enumerate(["White", "Black"])
                     if f'[{key} "JEPA{name}"]' in pgn), None)
        if side is None:
            continue
        event = re.search(r'OpenBench (\d+)', pgn)[1]
        rounds[event] = rounds.get(event, 0) + 1
        number = int(re.search(r'\[Round "(\d+)"', pgn)[1])
        assert number == rounds[event]
        moves = re.sub(r'\{[^}]*\}|\d+\.+', '', pgn.split('\n\n')[1]).split()[:-1]
        rows.append(" ".join([f"{event}-{number}", str(side), *moves]))
    assert len(rows) == 1800
    return rows


def save(name, results, dest):
    batches = [{}, {}, {}]
    for row in inputs(name):
        key, color, *moves = row.split()
        lines = results[key]
        assert len(lines) == len(moves[int(color)::2])
        batch = (int(key.split("-")[0]) % 100 + 1) // 12
        batches[batch][key] = {"side": int(color), "lines": lines}
    for i, batch in enumerate(batches):
        assert len(batch) == 600
        data = json.dumps(batch, separators=(",", ":")).encode()
        (dest / name / f"search-{i}.bin").write_bytes(gzip.compress(data, mtime=0))


def run(exe, name, rows, extend=False):
    weights = PUBLIC / "minnow" / f"JEPA{name}.nnue"
    result = subprocess.run([exe, weights] + (["extend"] if extend else []), text=True, check=True, stdout=subprocess.PIPE,
                            input="\n".join(rows) + "\n")
    return {key: lines for key, *lines in (row.split("|") for row in result.stdout.splitlines())}


def deepen(exe, name, rows, results):
    # Revisit short lines separately to preserve the first pass search state.
    extra = []
    for row in rows:
        key, side, moves = row.split(" ", 2)
        mask = "".join("1" if len(line.split()) < 6 else "0" for line in results[key])
        if "1" in mask:
            extra.append(f"{key} {side} {mask} {moves}")
    for key, updates in run(exe, name, extra, True).items():
        indices = [i for i, line in enumerate(results[key]) if len(line.split()) < 6]
        assert len(updates) == len(indices)
        for i, line in zip(indices, updates):
            results[key][i] = line


def batch(exe, name, rows):
    results = run(exe, name, rows)
    deepen(exe, name, rows, results)
    return results


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(max_workers=4) as pool:
        exe = Path(folder) / "search"
        subprocess.run(["g++", "-O3", "-DNDEBUG", "-std=c++17", "-mavx2", "-mfma",
                        "-mbmi2", HERE / "replay.cpp", "-o", exe], check=True)
        for name in ("minnow", "guppy"):
            rows = inputs(name)
            jobs = [pool.submit(batch, exe, name, rows[i:i+25]) for i in range(0, len(rows), 25)]
            save(name, {k: v for job in jobs for k, v in job.result().items()}, PUBLIC)
