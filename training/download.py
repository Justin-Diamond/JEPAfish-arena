"""Retain only anonymous annotated main lines from a CC0 Lichess monthly dump."""

import io
from pathlib import Path

import requests
import zstandard

URL = "https://database.lichess.org/standard/lichess_db_standard_rated_2016-04.pgn.zst"


def download(count=50000):
    Path("data").mkdir(exist_ok=True)
    with (
        requests.get(URL, stream=True, timeout=60) as r,
        open("data/lines.txt", "w", encoding="utf8") as out,
    ):
        r.raise_for_status()
        reader = zstandard.ZstdDecompressor().stream_reader(r.raw)
        n = 0
        for line in io.TextIOWrapper(reader, encoding="utf8", errors="ignore"):
            if line.startswith("1. ") and line.count("[%eval") >= 22:
                out.write(line)
                n += 1
                if n % 1000 == 0:
                    out.flush()
                    print(n, flush=True)
                if n >= count:
                    break


if __name__ == "__main__":
    download()
