"""Reproduce standings and the paired JEPAfish Elo difference from the published archive."""
import json
from pathlib import Path
from zipfile import ZipFile

from rr_ratings import estimate

ROOT = Path(__file__).resolve().parents[1]


def reproduce():
    trials = {}
    with ZipFile(ROOT / "Championship-Games.zip") as z:
        report = json.loads(z.read("championship.json"))
        for member in z.namelist():
            if member.startswith(("Manifests/", "Calibration/")):
                m = json.loads(z.read(member))
                r = m["results"]
                trials[r["dev"],r["base"]] = m
    assert len(trials) == 161 and report["final"] and report["counts"]["games"] == 15300
    names = [r["name"] for r in report["rows"]]
    levels = {f"Stockfish 19 ({n})": n for n in (1900,2200,2500,2800)}
    contrast = {}
    ratings = estimate(trials, names, levels, ("JEPAfish","Benchmark NNUE"), paired_gap=contrast)
    for r in report["rows"]:
        assert ratings[r["name"]] == [r["elo"],r["eloLo"],r["eloHi"]]
    return contrast


if __name__ == "__main__":
    result = reproduce()
    print(result)
    (ROOT / "bench/field_gap.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
