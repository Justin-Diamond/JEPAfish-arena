"""Export the verified 60+0.6 event for Arena playback and PGN downloads.

Run python bench/ltc_archive.py with the local audit receipts and replays.
Add --check to compare every published game and report with the originals.
Only the public match metadata, game scores, PGNs and player reports leave
the audit directory. The speed event has a separate index and PGN archive.
"""
import argparse
from collections import Counter
import gzip
from itertools import combinations
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/arena-ltc-250"
POOL = ROOT / "public/arena384"
PGNS = ROOT / "public/JEPAfish-60s-PGN.zip"
TC = "60+0.6"
IDS = set(range(875, 953))
NAMES = {
    "JEPAfish", "NNUE Benchmark", "Stockfish 19", "Stockfish 19 (2400)",
    "Lc0 0.32.1", "Smallbrain 7", "Weiss 2", "Koivisto 9", "PlentyChess 8",
    "Berserk 14", "Reckless 0.9.0", "TinyPawn David", "TinyPawn Goliath",
}
REPORT_FIELDS = set("""
    mode ply wallNs clockNs pv timeMs depth nodes nps seldepth hashfull tbhits
    eval mate current blendCp driftMse windowCp attempts retries failLow failHigh
    horizon tt predictions candidates ties horizons chosen rulesCp
""".split())
CHOSEN_FIELDS = set("move originPly current currentCp rulesCp blendedCp forecastCp forecastCps forecasts".split())


def read(path):
    return json.loads(path.read_bytes())


def install(path, data):
    if path.is_file() and path.read_bytes() == data:
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(path)


def pack(key, obj, check, pool=POOL):
    path = pool / f"{key}.bin"
    if check:
        assert json.loads(gzip.decompress(path.read_bytes())) == obj, path
    else:
        raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        install(path, gzip.compress(raw.encode("utf-8"), compresslevel=6, mtime=0))
    return path.stat().st_size


def game(test, number, opening, book, points, run=RUN):
    test_id = test["id"]
    key = f"{test_id}-{number}"
    item = read(run / "replays" / f"{key}.json")
    assert (item["testId"], item["gameNumber"]) == (test_id, number)
    sides = ["dev", "base"] if number % 2 else ["base", "dev"]
    names = [test[s] for s in sides]
    pgn = item["pgn"]
    head, body = pgn.split("\n\n", 1)
    tags = dict(re.findall(r'^\[(\w+) "([^"\n]*)"\]$', head, re.M))
    result = tags["Result"]
    assert re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", tags["Date"])
    assert tags["Termination"] in {"repetition", "checkmate", "insufficient material",
                                    "stalemate", "ply limit", "fifty moves", "time forfeit"}
    expected = dict(Event=f"OpenBench {test_id}", Site="Local", Date=tags["Date"],
                    Round=str(number), White=names[0], Black=names[1], Result=result,
                    Opening=opening, SearchLimit=TC, Termination=tags["Termination"], TimeControl=TC)
    assert head == "\n".join(f'[{k} "{v}"]' for k, v in expected.items()), key
    value = {"1-0": 1, "1/2-1/2": .5, "0-1": 0}[result]
    assert points == (value if number % 2 else 1 - value)

    # The importer checked move legality. Check the public position indices,
    # color, carried observations and clocks before delta-compressing the frames.
    assert re.fullmatch(r"[a-zA-Z0-9 +.?=,#%:{}\[\]/-]+", body), key
    tokens = re.sub(r"\{[^{}]*\}|\d+\.\s+", "", body).split()
    assert tokens.pop() == result and tokens[:len(book)] == book
    frames = item["frames"]
    assert len(frames) == len(tokens) + 1
    old = [{}, {}]
    clocks = [60_000_000_000] * 2
    changes = []
    flag = None
    for ply, frame in enumerate(frames):
        if ply == len(tokens) and tags["Termination"] == "time forfeit":
            assert set(frame) == {"engines", "flag"}
            flag = frame["flag"]
            assert set(flag) == {"side", "wallNs", "overNs"}
            assert flag["side"] == sides[ply % 2]
            assert flag["wallNs"] - clocks[ply % 2] == flag["overNs"] >= 250_000_000
        else:
            assert set(frame) == {"engines"}
        reports = frame["engines"]
        if ply < len(book) or ply == len(tokens):
            assert reports == old
            changes.append([])
            continue
        side = ply % 2
        assert len(reports) == 2 and old[1-side] == reports[1-side]
        report = reports[side]
        assert report.keys() <= REPORT_FIELDS and report["ply"] == ply
        assert report["mode"] == test[sides[side] + "_options"]
        if report["mode"] in {"greedy", "multioracle"}:
            chosen = report["chosen"]
            assert chosen.keys() <= CHOSEN_FIELDS and chosen["originPly"] == 1
            assert re.fullmatch(r"[a-h][1-8][a-h][1-8][qrbn]?", chosen["move"])
        else:
            assert "chosen" not in report
        assert re.fullmatch(r"[a-h1-9KQRBNO0x+=#. -]*", report.get("pv", "")), key
        clocks[side] -= report["wallNs"]
        assert clocks[side] > -250_000_000
        clocks[side] += 600_000_000
        assert report["clockNs"] == clocks[side]
        changes.append([[side, report]])
        old = reports
    listing = dict(id=key, testId=test_id, gameNumber=number, names=names,
                   result=result, opening=opening)
    replay = dict(pgn=pgn, testId=test_id, gameNumber=number, changes=changes)
    if flag:
        replay["flag"] = flag
    return listing, replay


def batch(match, book, check, run=RUN, pool=POOL):
    i = match["id"]
    receipt = (run / "verified" / f"{i}.txt").read_text(encoding="utf-8")
    assert receipt.startswith(f"#{i} verified 100 legal games, 50 paired starts,")
    trial = read(run / f"match-{i}.json")
    cfg, results = trial["config"], trial["results"]
    assert match["done"] and results["id"] == i and not results["error"]
    assert cfg["tc"] == cfg["base_tc"] == results["tc"] == TC
    assert (cfg["initial_ns"], cfg["inc_ns"], cfg["time_margin_ns"]) == (
        60_000_000_000, 600_000_000, 250_000_000)
    assert cfg["book"] == "final50.txt" and cfg["games"] == 100
    assert {cfg["dev_mode"], cfg["base_mode"]} <= {"external", "tuned", "super", "greedy", "multioracle"}
    assert cfg["dev_label"] == results["dev"] and cfg["base_label"] == results["base"]
    assert len(trial["pairs"]) == 50 and set(trial["openings"]) == set(book)
    assert [p["opening"] for p in trial["pairs"]] == trial["openings"]
    fields = ("id", "dev", "base", "games", "wins", "draws", "losses")
    assert all(match[k] == results[k] for k in fields) and match["games"] == 100
    test = {k: match[k] for k in fields}
    test.update(test_mode="GAMES", max_games=100, finished=True, dev_options=cfg["dev_mode"],
                base_options=cfg["base_mode"], tc=TC, btc=TC, book_name=cfg["book"], scope="tournament")
    outcomes = Counter(p for pair in trial["pairs"] for p in pair["dev_points"])
    assert [outcomes[x] for x in (1, .5, 0)] == [test[k] for k in fields[-3:]]
    pairs = Counter(sum(p["dev_points"]) for p in trial["pairs"])
    assert [pairs[i/2] for i in range(5)] == results["penta"]
    test.update(zip(("LL", "LD", "DD", "DW", "WW"), results["penta"]))

    games, pgns, size = [], [], 0
    for chunk in range(10):
        items = []
        for j in range(10 * chunk, 10 * chunk + 10):
            pair = trial["pairs"][j//2]
            name = pair["opening"]
            row, record = game(test, j+1, name, book[name], pair["dev_points"][j%2], run)
            games.append(row)
            items.append(record)
            pgns.append(record["pgn"].strip())
        size += pack(f"{i}-{chunk}", items, check, pool)
    filename = f'{i} - {test["dev"]} vs {test["base"]}.pgn'
    return {"test": test, "games": games}, filename, ("\n\n".join(pgns) + "\n").encode(), size


def export(check):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    table = read(RUN / "standings.json")
    assert table["final"] and table["audited_only"] and table["games"] == 7800
    matches = sorted(table["matches"], key=lambda row: row["id"])
    assert len(matches) == len(IDS) and {m["id"] for m in matches} == IDS
    assert {frozenset((m["dev"], m["base"])) for m in matches} == set(map(frozenset, combinations(NAMES, 2)))
    export_matches(matches, check, run=RUN, pool=POOL, pgns_zip=PGNS)


def export_matches(matches, check, *, run, pool, pgns_zip):
    """Archive an explicitly validated set of matches at the caller's destination."""
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    ids = {m["id"] for m in matches}
    assert len(matches) == len(ids)
    for other in ("index", "pilots", "reference", "calibrations"):
        archive = json.loads(gzip.decompress((POOL / f"{other}.bin").read_bytes()))
        assert not ids.intersection(item["test"]["id"] for item in archive)
    lines = (ROOT / "bench/final50.txt").read_text(encoding="utf-8").splitlines()
    book = {name.strip(): sans.split() for name, sans in
            (line.split("|") for line in lines if line.strip() and not line.startswith("#"))}
    assert len(book) == 50
    index, filenames, size = [], [], 0
    with NamedTemporaryFile(suffix=".zip", dir=run) as tmp:
        with ZipFile(pgns_zip if check else tmp, "r" if check else "w") as archive:
            for match in matches:
                record, name, pgns, length = batch(match, book, check, run, pool)
                size += length
                index.append(record)
                filenames.append(name)
                if check:
                    assert archive.read(name) == pgns
                else:
                    archive.writestr(ZipInfo(name), pgns, compress_type=ZIP_DEFLATED)
            assert archive.namelist() == filenames
        if not check:
            tmp.seek(0)
            install(pgns_zip, tmp.read())
    size += pack("long", index[::-1], check, pool)
    print("Verified" if check else "Exported", len(index), f"matches, {100*len(index):,} games,",
          f"{size:,} replay bytes and {pgns_zip.stat().st_size:,} PGN ZIP bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    export(parser.parse_args().check)
