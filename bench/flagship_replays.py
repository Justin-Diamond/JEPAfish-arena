"""Publish completed calibration series by direct link, outside the ranked field."""
import argparse
import hashlib
import json
from pilot_replays import ROOT, OUT, pack, catalogue, archive

INDEX = OUT / "calibrations.bin"


def update(check, final):
    sheet = json.loads((ROOT/"public/study-data/flagship-ladder.json").read_bytes())
    if final:
        assert sheet["complete"] and sheet["games"] == 1200
    occupied = {x["test"]["id"] for filename in ["index.bin","pilots.bin"] for x in catalogue(OUT/filename)}
    prior = catalogue(INDEX)
    existing = {x["test"]["id"]: x for x in prior}
    next_rows = {}
    for stage in sheet["rows"]:
        if not stage["elo"]:
            continue
        assert stage["games"] == 400
        for match in stage["matches"]:
            test = match["id"]
            assert test not in occupied and test not in next_rows
            stamp = ROOT / "runs/flagship-ladder" / stage["tag"] / f'{match["level"]}.verified'
            raw = (ROOT/f"runs/match-{test}.json").read_bytes()
            assert stamp.read_text().strip() == hashlib.sha256(raw).hexdigest()
            trial = json.loads(raw)
            assert trial["sha256"]["dev"] == stage["sha256"]
            assert trial["sha256"]["dev_pred"] == stage["predictorSha256"]
            assert trial["config"]["dev_mode"] == "super"
            assert trial["config"]["base_config"]["UCI_Elo"] == match["level"]
            paths = [OUT/f"{test}-{i}.bin" for i in range(10)]
            item = existing.get(test)
            if check or not item or not all(p.is_file() for p in paths):
                item = pack(test, paths, check)
            item["test"]["scope"]="calibration"
            assert item["test"]["dev"] == stage["name"]
            assert item["test"]["base"] == f'Stockfish 19 ({match["level"]})'
            assert len(item["games"]) == 100
            next_rows[test] = item
    assert set(existing) <= set(next_rows)
    rows = [next_rows[k] for k in sorted(next_rows)]
    if check:
        assert rows == prior
    elif rows != prior:
        archive.store("calibrations",rows)
    print("Calibration archive", len(rows)*100, "games")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    cli.add_argument("--final",action="store_true")
    args=cli.parse_args()
    update(args.check, args.final)
