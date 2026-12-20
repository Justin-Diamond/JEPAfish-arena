"""Package the finished tournament and verify score, replay and judge totals."""

from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import re

from championship import CANDIDATE, FIELD, LOCAL, LADDER, ROOT
from compile_championship import read, out, RUNS, DISPLAY, RELEASE
from standings import render


def published(text):
    text = text.replace("JEPA Chess 0.1", "JEPAfish Research").replace(
        "JEPA Chess", "JEPAfish contributors"
    )
    for original, label in DISPLAY.items():
        text = text.replace(original, label)
    assert not re.search(r"(?i)[a-z]:[\\/]+users[\\/]", text)
    return text


def publish():
    data = read(ROOT / "championship.json")
    assert data["final"] and data["rows"][0]["name"] == RELEASE
    candidate = data["rows"][0]
    matches = {m["name"]: m for m in data["matches"]}
    rivals = {r["name"]: r for r in data["rows"][1:]}
    assert set(rivals) == set(matches) == {"Benchmark NNUE"} | set(FIELD)
    assert len(matches) == len(data["matches"]) == len(data["rows"]) - 1
    assert set(read(RUNS / "common.json")["engines"]) == set(LOCAL) | set(FIELD) | {
        CANDIDATE
    }
    assert (
        candidate["parameters"] == 201481 + 3 * 66112
        and sum(data["horizons"].values()) == candidate["moves"]
    )
    totals = Counter()
    stats = Counter()
    with ZipFile(
        ROOT / "Championship-Games.zip", "w", compression=ZIP_DEFLATED, compresslevel=6
    ) as z:
        for name, m in matches.items():
            test = m["id"]
            r = rivals[name]
            assert m["verified"] and (out / f"{test}.verified").exists()
            assert m["games"] == m["w"] + m["d"] + m["l"] == r["games"]
            assert (m["w"], m["d"], m["l"]) == (r["l"], r["d"], r["w"])
            assert abs(m["scorePct"] + r["scorePct"] - 100) < 0.011
            assert m["oppAcpl"] == r["acpl"] and r["n"] > 0
            assert r["parameters"] is not None and r["mb"] > 0
            if m["group"] == "External":
                for key in ("w", "d", "l", "games"):
                    stats[key] += m[key]
            totals[m["group"]] += m["games"]
            slug = re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-")
            tag = f"{test:03}-{slug}"
            pgn = []
            scores = Counter()
            for num in range(1, m["games"] + 1):
                replay = read(RUNS / "replays" / f"{test}-{num}.json")
                assert (replay["testId"], replay["gameNumber"]) == (test, num)
                body = published(replay["pgn"]).strip()
                heads = dict(
                    re.findall(r'^\[(\w+) "([^"]*)"\]$', body, flags=re.MULTILINE)
                )
                assert heads["White"] == (RELEASE if num % 2 else name)
                assert heads["Black"] == (name if num % 2 else RELEASE)
                result = heads["Result"]
                scores[
                    "d"
                    if result == "1/2-1/2"
                    else "w"
                    if (result == "1-0") == bool(num % 2)
                    else "l"
                ] += 1
                pgn.append(body)
            assert all(m[k] == scores[k] for k in "wdl")
            z.writestr(f"{m['group']}/{tag}.pgn", "\n\n".join(pgn) + "\n")
            z.writestr(
                f"Manifests/{tag}.json",
                published((RUNS / f"match-{test}.json").read_text(encoding="utf8")),
            )
            z.writestr(
                f"Judge/{tag}.json",
                published((out / f"{test}.json").read_text(encoding="utf8")),
            )
        z.write(ROOT / "championship.json", "championship.json")
        shared = read(RUNS / "common.json")
        keep = {CANDIDATE, "HQ supervised"} | set(FIELD)
        shared["engines"] = {k: v for k, v in shared["engines"].items() if k in keep}
        for pos in shared["positions"]:
            pos["choices"] = {k: v for k, v in pos["choices"].items() if k in keep}
        for details in shared["engines"].values():
            options = details.get("options", {})
            if "Model" in options:
                options["Model"] = "models/" + Path(options["Model"]).name
        z.writestr("shared-positions.json", published(json.dumps(shared, indent=2)))
        z.write(ROOT / "bench/final50.txt", "openings.txt")
        z.write(ROOT / "bench/retest100.txt", "benchmark-opening-pool.txt")
        z.writestr(
            "README.txt",
            "JEPAfish v1 | Local OpenBench championship\n\nPlay at https://justin-diamond.github.io/JEPAfish/?play=1\n\nPublic display names replace internal test labels. Audit hashes refer to original local files before the name change.\n\n"
            + "\n\n".join(data["notes"])
            + "\n\nPGNs are organized by opponent. The file number is the OpenBench test ID. Each manifest includes hashes and opening-pair outcomes. Judge logs contain the sampled positions, chosen moves and reference scores. Use the dashboard archive to view the original engine telemetry.\n",
        )
    with ZipFile(ROOT / "Championship-Games.zip") as games:
        assert games.testzip() is None
        assert len([n for n in games.namelist() if n.endswith(".pgn")]) == len(matches)
    assert all(stats[k] == candidate[k] for k in ("games", "w", "d", "l"))
    assert candidate["games"] == totals["External"]
    assert candidate["n"] == sum(
        read(out / f"{m['id']}.json")["dev"]["n"]
        for m in matches.values()
        if m["group"] == "External"
    )
    (ROOT / "Championship.html").write_text(render(data), encoding="utf8")
    print(
        "Validated",
        sum(totals.values()),
        "games in",
        len(matches),
        "tests",
        dict(totals),
    )
    print("Game archive", (ROOT / "Championship-Games.zip").stat().st_size, "bytes")


if __name__ == "__main__":
    publish()
