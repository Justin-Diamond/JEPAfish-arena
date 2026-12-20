"""Pack audited experimental matches separately from the tournament.

Run bench/pilot_replays.py once, --watch to publish every ten seconds, or
--check to compare the catalogue and every batch against the saved replays.
There is no fixed number of experimental matches. Stop --watch with Ctrl+C.
"""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
import time

import four_replays as archive

ROOT = archive.ROOT
OUT = archive.OUT
SUPER = ROOT / "runs/super384"
GRID = ROOT / "runs/grid384"
INDEX = OUT / "pilots.bin"


def read(path):
    return json.loads(path.read_bytes())


def catalogue(path):
    return json.loads(gzip.decompress(path.read_bytes())) if path.is_file() else []


def discover():
    """Use the two experiment audit formats. Do not discover arbitrary match files."""
    selected = {}

    def include(test, metadata=None, message=None, signature=None):
        assert type(test) is int and test > 0, test
        raw = (ROOT / f"runs/match-{test}.json").read_bytes()
        result = json.loads(raw)["results"]
        assert result["id"] == test and not result["error"]
        n = result["games"]
        assert n > 0 and n % 10 == 0
        if metadata:
            for k in ("id", "dev", "base", "games", "tc", "penta"):
                assert metadata[k] == result[k], (test, k)
            for key, short in (("wins", "w"), ("draws", "d"), ("losses", "l")):
                assert metadata.get(key, metadata.get(short)) == result[key], (test, key)
        if message is not None:
            assert message.startswith(f"#{test} verified {n} legal games"), test
        if signature:
            assert signature["match"] == sha256(raw).hexdigest(), test
        selected[test] = result

    for marker in SUPER.glob("*.verified"):
        summary = marker.with_suffix(".json")
        if not summary.is_file():
            continue
        row = read(summary)
        assert row.get("error") is False, summary
        include(row["id"], row, marker.read_text(encoding="utf-8-sig").strip())

    reports = GRID / "results.json"
    if reports.is_file():
        for row in read(reports)["matches"]:
            if row.get("verified") is True:
                include(row["id"], row, signature=row.get("sha256"))
    for marker in GRID.glob("*.verified"):
        if not re.fullmatch(r"[1-9]\d*", marker.stem):
            continue
        proof = read(marker)
        include(int(marker.stem), message=proof["message"], signature=proof["sha256"])

    occupied = {x["test"]["id"] for x in catalogue(OUT / "index.bin")}
    if occupied.intersection(selected):
        raise ValueError("Experiment overlaps the existing 384 catalogue")
    return selected


def pack(test, files, check):
    if check or all(p.is_file() for p in files):
        # Verify and reuse already published batches, including those from a
        # previous run interrupted between the last batch and the index write.
        item = archive.batch(test, check=True)
    elif any(p.exists() for p in files):
        # Finish an interrupted set without replacing any existing game file.
        with tempfile.TemporaryDirectory(prefix="pilot-") as tmp:
            previous = archive.OUT
            try:
                archive.OUT = Path(tmp)
                item = archive.batch(test)
            finally:
                archive.OUT = previous
            for path in files:
                built = (Path(tmp) / path.name).read_bytes()
                if path.exists():
                    assert gzip.decompress(path.read_bytes()) == gzip.decompress(built), path
                else:
                    archive.write(path, built)
    else:
        item = archive.batch(test)
    item["test"]["scope"] = "pilot"
    return item


def update(check=False):
    if not check:
        OUT.mkdir(parents=True, exist_ok=True)
    selected = discover()
    old = catalogue(INDEX)
    by_id = {row["test"]["id"]: row for row in old}
    assert len(by_id) == len(old) and not by_id.keys() - selected.keys()
    entries = []
    for test in sorted(selected, reverse=True):
        r = selected[test]
        files = [OUT / f"{test}-{i}.bin" for i in range(r["games"] // 10)]
        item = by_id.get(test)
        if check or item is None or not all(p.is_file() for p in files):
            item = pack(test, files, check)
            if not check:
                print("Packed", test, r["games"], "games", flush=True)
        t = item["test"]
        assert t["scope"] == "pilot" and len(item["games"]) == r["games"]
        assert all(t[k] == r[k] for k in ("id", "dev", "base", "games", "wins", "draws", "losses", "tc"))
        entries.append(item)
    if check:
        assert INDEX.is_file() and old == entries
        print("Verified", len(entries), "matches,", sum(len(e["games"]) for e in entries), "games")
    elif old != entries or not INDEX.is_file():
        archive.store("pilots", entries)
        print("Published", len(entries), "experimental matches", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Auditing requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        while True:
            try:
                update(args.check)
            except (PermissionError, json.JSONDecodeError) as exc:
                if not args.watch:
                    raise
                print("Retrying after a concurrent write", exc, flush=True)
            if not args.watch:
                break
            time.sleep(10)
    except KeyboardInterrupt:
        if not args.watch:
            raise
