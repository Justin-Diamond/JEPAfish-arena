"""Export or verify JEPAfish Arena's public OpenBench PGNs from the replay batches.

Run python bench/export_openbench_pgn.py to build, or add --check to compare the
published ZIP to the verified field and every source PGN. Python stdlib only.
"""
import argparse
from collections import Counter
import csv
import gzip
import io
from itertools import combinations
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "public"
POOL = WEB / "arena384"
OUT = WEB / "JEPAfish-OpenBench-PGN.zip"

README = """JEPAfish Arena | OpenBench round robin
=======================================
{players} engines | {pairings} matches | {games:,} games | 20 ms per move

Open matches.csv to find a match by engine or OpenBench test number.
The games folder contains one PGN per match. Each file holds 100 games
in round order, with the colors reversed for each of 50 opening pairs.
The first listed engine plays White in odd rounds. Wins, draws, losses
and score in the index are from that engine's perspective.

The Event tag gives the OpenBench test number. Round identifies a game
within the test. White and Black use the public standings names, resolved
by test ID and color because some older runs shared engine labels.
The moves, move annotations, results and remaining PGN tags are preserved.

The JEPAfish Arena replay archive supplies these local OpenBench games.
Only verified matches in the active standings are included. The separate
calibrations, retired pairings and unrated experiments are excluded.

JEPAfish Arena by Justin Diamond · https://github.com/Justin-Diamond/JEPAfish
Credit Justin Diamond when sharing the original analysis. Link to the
source and license and note any changes. This applies to the original
analysis only. The individual moves and game results remain freely usable.
Creative Commons Attribution 4.0 · https://creativecommons.org/licenses/by/4.0/
"""


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".bin" else raw)


def sources():
    # An active match can be stored in an older or pilot archive. Use the
    # verified field for membership and the original index for PGN identities.
    batches = {}
    for folder, index in [(ROOT / "official", "index.bin"),
                          (ROOT / "supplement", "index.json"),
                          (POOL, "index.bin"), (POOL, "pilots.bin")]:
        doc = read(folder / index)
        for test in (doc["tests"] if isinstance(doc, dict) else (row["test"] for row in doc)):
            assert test["id"] not in batches, test["id"]
            batches[test["id"]] = (folder, test)
    # Test 840 was first archived separately as a Stockfish 19 reference.
    # Only include it if the current rated field actually selects its ID.
    if (POOL / "reference.bin").is_file():
        for row in read(POOL / "reference.bin"):
            test = row["test"]
            batches.setdefault(test["id"], (POOL, test))
    return batches


def series(match, names, source):
    folder, test = source
    number = match["id"]
    assert test["games"] == match["games"] == 100 and match["verified"], number
    first, second = (names[match[k]] for k in ("dev", "base"))
    players = {test["dev"]: first, test["base"]: second}
    assert len(players) == 2 and first != second
    games = {}
    results = Counter()
    for batch in range(10):
        records = read(folder / f"{number}-{batch}.bin")
        assert len(records) == 10
        for record in records:
            n = record["gameNumber"]
            assert record["testId"] == number and (n - 1) // 10 == batch and n not in games
            header, moves = record["pgn"].strip().split("\n\n", 1)
            tags = dict(re.findall(r'^\[(\w+) "([^"\n]*)"\]$', header, re.M))
            assert tags["Event"] == f"OpenBench {number}" and tags["Round"] == str(n)
            assert tags["Site"] == "Local" and tags["SearchLimit"] == "MT=20"
            assert tags["Result"] == moves.rsplit(None, 1)[-1]
            colors = (test["dev"], test["base"]) if n % 2 else (test["base"], test["dev"])
            assert (tags["White"], tags["Black"]) == colors, (number, n)
            outcome = {"1-0": 1, "1/2-1/2": 0, "0-1": -1}[tags["Result"]]
            results[outcome if n % 2 else -outcome] += 1
            for key in ("White", "Black"):
                original = tags[key]
                tag = f'[{key} "{original}"]'
                assert header.count(tag) == 1
                header = header.replace(tag, f'[{key} "{players[original]}"]')
            games[n] = (tags["Opening"], header + "\n\n" + moves)

    assert all(games[i][0] == games[i+1][0] for i in range(1, 101, 2))
    counts = tuple(results[k] for k in (1, 0, -1))
    assert counts == (match["w"], match["d"], match["l"]), number
    assert counts == (test["wins"], test["draws"], test["losses"]), number
    text = "\n\n".join(games[n][1] for n in range(1, 101)) + "\n"
    return first, second, counts, text


def files():
    field = read(POOL / "field.json")
    assert field["final"] and field["poolComplete"]
    players = len(field["rows"])
    pairings = players * (players - 1) // 2
    games = pairings * 100
    assert players >= 2 and field["counts"]["games"] == games
    with (WEB / "study-data/field.csv").open(encoding="utf-8-sig", newline="") as f:
        standings = list(csv.DictReader(f))
    names = {r["engine_id"]: r["engine"] for r in standings}
    assert len(names) == len(set(names.values())) == len(standings) == players
    assert set(names) == {r["name"] for r in field["rows"]}
    assert all(re.fullmatch(r"[A-Za-z0-9][ A-Za-z0-9.()_,=-]+", n) for n in names.values())
    matches = sorted(field["matches"], key=lambda m: m["id"])
    assert len(matches) == len({m["id"] for m in matches}) == pairings
    assert {frozenset((m["dev"], m["base"])) for m in matches} == {
        frozenset(pair) for pair in combinations(names, 2)
    }

    lookup = sources()
    totals = {n: Counter() for n in names.values()}
    index = io.StringIO(newline="")
    table = csv.writer(index, lineterminator="\n")
    table.writerow(["test_id", "engine", "opponent", "games", "wins", "draws", "losses",
                    "score_pct", "pgn"])
    yield "README.txt", README.format(players=players, pairings=pairings, games=games)
    for m in matches:
        a, b, (w, d, loss), text = series(m, names, lookup[m["id"]])
        filename = f'games/{m["id"]} - {a} vs {b}.pgn'
        totals[a].update(wins=w, draws=d, losses=loss)
        totals[b].update(wins=loss, draws=d, losses=w)
        table.writerow([m["id"], a, b, m["games"], w, d, loss, w + d/2, filename])
        yield filename, text
    for row in standings:
        scores = totals[row["engine"]]
        assert sum(scores.values()) == int(row["games"]) == (players - 1) * 100
        assert all(scores[k] == int(row[k]) for k in ("wins", "draws", "losses")), row["engine"]
    yield "matches.csv", index.getvalue()


def main():
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    check = cli.parse_args().check
    buf = io.BytesIO()
    with ZipFile(OUT if check else buf, "r" if check else "w") as archive:
        expected = []
        for name, text in files():
            expected.append(name)
            if check:
                assert archive.read(name) == text.encode("utf-8"), name
            else:
                # Fixed ZIP timestamps make repeated exports deterministic.
                archive.writestr(ZipInfo(name), text.encode("utf-8"), compress_type=ZIP_DEFLATED)
        assert archive.namelist() == expected
    if not check:
        OUT.write_bytes(buf.getbuffer())
    pairings = sum(path.endswith(".pgn") for path in expected)
    print("Verified" if check else "Exported", pairings, f"matches and {pairings * 100:,} games,", OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
