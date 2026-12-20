"""Build a static read-only copy of every verified championship replay for Pages."""

import gzip
import json
import re
from collections import Counter
from itertools import combinations
from urllib.error import URLError
from urllib.request import urlopen

from compile_championship import RELEASE, ROOT, RUNS, read
from publish_championship import published

BENCHMARK = "Benchmark NNUE"
HISTORIC = (82, 81)
PROJECTION = "http://127.0.0.1:5180/api/projection"


def store(output, name, value):
    text = published(json.dumps(value, separators=(",", ":"), allow_nan=False))
    body = gzip.compress(text.encode(), compresslevel=6, mtime=0)
    path = output / (name + ".bin")
    path.write_bytes(body)
    assert gzip.decompress(path.read_bytes()) == text.encode()


def validate_ids(matches):
    counts = Counter(m["id"] for m in matches)
    if HISTORIC[0] in counts:
        raise ValueError(
            "OpenBench test #82 is reserved for the archived Stockfish win (#82/81). "
            "The new tournament also uses #82. Re-run that pairing under a free ID "
            "and regenerate the audited snapshot before export. See bench/README.md."
        )
    duplicates = [str(i) for i, count in counts.items() if count > 1]
    if duplicates:
        raise ValueError("Duplicate OpenBench test IDs in the tournament: " + ", ".join(duplicates))


def historic_assets(output):
    """Retain the original game and its original forecasts across clean checkouts."""
    game_file, examples_file = output / "historic.bin", output / "examples.bin"
    local = RUNS / "replays" / "82-81.json"
    if game_file.exists():
        archive = json.loads(gzip.decompress(game_file.read_bytes()))
    elif local.is_file():
        _, archive = replay(*HISTORIC)
    else:
        raise FileNotFoundError("Restore official/historic.bin to keep the archived game #82/81.")
    if (
        (archive["testId"], archive["gameNumber"]) != HISTORIC
        or len(archive["changes"]) <= 62
        or not all(tag in archive["pgn"] for tag in (
            '[White "JEPAfish"]', '[Black "Stockfish 19"]', '[Result "1-0"]', '40. Qg5#'
        ))
    ):
        raise ValueError("The archived replay must be JEPAfish’s win over Stockfish 19 in #82/81.")
    if examples_file.exists():
        examples = json.loads(gzip.decompress(examples_file.read_bytes()))
    elif local.is_file() and (RUNS / "match-82.json").is_file():
        examples = examples_for(*HISTORIC)
    else:
        raise FileNotFoundError("Restore official/examples.bin for the original #82/81 forecasts.")
    chosen = examples.get("62/chosen", {})
    if chosen.get("model") != "flex6.nnue" or chosen.get("candidate") != "a6b7":
        raise ValueError("Expected the original forecast for 32.Bxb7 in official/examples.bin.")
    if not game_file.exists():
        store(output, "historic", archive)
    if not examples_file.exists():
        store(output, "examples", examples)


def replay(test, num):
    raw = read(RUNS / "replays" / f"{test}-{num}.json")
    assert (raw["testId"], raw["gameNumber"]) == (test, num)
    pgn = published(raw["pgn"])
    headers = dict(re.findall(r'^\[(\w+) "([^"]*)"\]', pgn, re.MULTILINE))
    # Store only the changed report. Verify that restoring it is lossless.
    changes, last = [], [{}, {}]
    for frame in raw["frames"]:
        diff = [[i, r] for i, r in enumerate(frame["engines"]) if last[i] != r]
        changes.append(diff)
        for i, current in diff:
            last[i] = current
        assert frame == {"engines": last}
    return headers, {"pgn": pgn, "testId": test, "gameNumber": num, "changes": changes}


def pack_match(output, test, dev, base, count, expected_pgn=None):
    """Compress a match independently, keeping the collection's own game index."""
    games = []
    batch = []
    for num in range(1, count + 1):
        headers, item = replay(test, num)
        names = [headers["White"], headers["Black"]]
        assert names[(num - 1) % 2] == dev and names[num % 2] == base
        if expected_pgn is not None and item["pgn"].strip() != expected_pgn[num - 1]:
            raise ValueError(f"PGN mismatch for test #{test} game {num}")
        games.append(
            {
                "id": f"{test}-{num}",
                "testId": test,
                "gameNumber": num,
                "names": names,
                "result": headers["Result"],
                "opening": headers["Opening"],
            }
        )
        batch.append(item)
        if len(batch) == 10 or num == count:
            store(output, f"{test}-{(num - 1) // 10}", batch)
            batch = []
    return games


def options(config, side):
    player = config[side + "_label"]
    if player == RELEASE:
        return f"4 / 6 / 8 plies · forecast scoring · {config['hash']} MiB hash"
    if player == BENCHMARK:
        return f"Supervised NNUE · no forecast · {config['hash']} MiB hash"
    assert config[side + "_mode"] == "external"
    supplied = config.get(side + "_config", {})
    return " · ".join(f"{k}={v}" for k, v in supplied.items()) or "Default settings"


def export():
    output = ROOT / "official"
    output.mkdir(exist_ok=True)
    report = read(ROOT / "championship.json")
    fish, baseline, rivals = (
        report["matches"],
        report["benchmarkMatches"],
        report["rivalMatches"],
    )
    field = set(read(ROOT / "bench" / "field.json"))
    assert report["final"] and len(fish) == len(field) + 1
    assert len(baseline) == len(field) and len(rivals) == len(field) * (len(field) - 1) // 2
    assert all(m["dev"] == RELEASE for m in fish)
    assert all(m["dev"] == BENCHMARK and m["name"] in field for m in baseline)
    assert all({m["dev"], m["name"]} <= field for m in rivals)
    matches = fish + baseline + rivals
    validate_ids(matches)
    roster = {r["name"] for r in report["rows"]}
    assert roster == field | {RELEASE, BENCHMARK} and len(roster) == len(report["rows"])
    assert {frozenset((m["dev"], m["name"])) for m in matches} == {
        frozenset(pair) for pair in combinations(roster, 2)
    }
    direct = next(m for m in fish if m["name"] == BENCHMARK)
    assert {m["name"] for m in fish} - {BENCHMARK} == {m["name"] for m in baseline}
    # Check the projection API and source weights before replacing any batches.
    examples = examples_for(direct["id"], 1)
    historic_assets(output)

    tests, games = [], []
    weights = {}
    for match in matches:
        test = match["id"]
        assert match["verified"]
        manifest = read(RUNS / f"match-{test}.json")
        config, results = manifest["config"], manifest["results"]
        dev = match["dev"]
        assert (dev, match["name"]) == (config["dev_label"], config["base_label"])
        assert not results["error"] and match["games"] == results["games"] == 100
        # Check every in-engine file against the immutable digest recorded at
        # match start. The public build also checks the actual browser weights.
        for side, name in (("dev", dev), ("base", match["name"])):
            if name == RELEASE:
                files = {
                    "": "engine/JEPAfish-v1.nnue",
                    "_pred": "engine/JEPAfish-v1.nnue.pred",
                }
            elif name == BENCHMARK:
                files = {"": "opponents/hq-baseline.nnue"}
                assert side + "_pred" not in manifest["sha256"]
            else:
                continue
            for suffix, path in files.items():
                digest = manifest["sha256"][side + suffix]
                assert weights.setdefault(path, digest) == digest
        tests.append(
            dict(
                id=test,
                dev=dev,
                base=match["name"],
                test_mode="GAMES",
                games=match["games"],
                max_games=match["games"],
                finished=True,
                wins=match["w"],
                draws=match["d"],
                losses=match["l"],
                dev_options=options(config, "dev"),
                base_options=options(config, "base"),
                tc=config["tc"],
                btc=config["base_tc"],
                book_name=config["book"],
                **dict(zip(("LL", "LD", "DD", "DW", "WW"), results["penta"])),
            )
        )
        games.extend(pack_match(output, test, dev, match["name"], match["games"]))
        print("Packed", test, len(games))
    assert (
        len(games) == len({v["id"] for v in games}) == sum(m["games"] for m in matches)
    )
    store(output, "benchmark", examples)
    store(output, "games", games)
    store(output, "index", {"tests": tests, "weights": weights})


def examples_for(test, number, focus=None):
    examples = {}
    featured = read(RUNS / f"replays/{test}-{number}.json")
    manifest = read(RUNS / f"match-{test}.json")
    model = manifest["config"]["dev_model"]
    if focus is None:
        focus = 62 if (test, number) == HISTORIC else 24
    for i, frame in enumerate(featured["frames"][:-1]):
        # The first player in the match is Black in even-numbered games.
        r = frame["engines"][(number - 1) % 2]
        if r.get("ply") == i and r.get("forecast"):
            for suffix in ("", "/chosen"):
                key = f"{i}{suffix}"
                url = f"{PROJECTION}/{test}/{number}/{key}"
                try:
                    with urlopen(url, timeout=30) as f:
                        projection = json.load(f)
                except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                    raise RuntimeError(
                        f"Cannot load {url}. Start npm run dev from this project "
                        "on port 5180 and leave it running during export."
                    ) from exc
                if projection:
                    if projection["model"] != model or projection["ply"] != i:
                        raise ValueError(f"Projection mismatch at {url}. Expected {model} at ply {i}.")
                    examples[key] = projection
    for required in (str(focus), f"{focus}/chosen"):
        if required not in examples:
            raise RuntimeError(
                f"Missing projection at {PROJECTION}/{test}/{number}/{required}. "
                f"Check engine/jepa.exe, models/{model} and its .pred file against runs/match-{test}.json."
            )
    print("Featured projections", len(examples))
    return examples


if __name__ == "__main__":
    export()
