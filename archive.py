"""Read the first 20 games from a local OpenBench test without extracting files."""
import bz2
import json
import re
import sys
import tarfile
from pathlib import Path


def preview(path):
    games = []
    with tarfile.open(path, "r:") as archive:
        for member in archive:
            if not member.isfile():
                continue
            with bz2.BZ2File(archive.extractfile(member)) as f:
                raw = f.read(4_000_001)
            parts = re.split(r'(?m)(?=^\[Event ")', raw.decode("utf8", "replace"))
            if len(raw) > 4_000_000:
                parts.pop()
            games.extend(p.strip() for p in parts if p.strip())
            if len(games) >= 20:
                break
    return games[:20]


if __name__ == "__main__":
    print(json.dumps(preview(Path(".openbench/Media/PGNs") / f"{int(sys.argv[1])}.pgn.tar")))

