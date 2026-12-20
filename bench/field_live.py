"""Publish the extended Arena while preserving the 23-player snapshot."""
import argparse
import json
import time
import traceback
from zipfile import ZipFile

from four_telemetry import build, DEST, read
from four_ratings import ACTIVE, field_trials
from four_live import status, write, WEB
from pilot_ratings import estimates
from pilot_replays import catalogue, INDEX

SNAPSHOT=DEST.with_name("field.json")
TARGET=WEB/"field.json"

def active_status():
    return [row for row in status() if row["name"] in ACTIVE]


def profiles_ready(data, profiles):
    """Match each added leg to exactly one replay set and check the pilot telemetry.

    The original rival-only games use the separate championship archive. Later
    games are in either the 384 catalogue or the pilot catalogue. A pilot can
    become ranked without changing the ID, orientation or original PGN labels.
    """
    available = {}
    for path in (WEB / "index.bin", WEB / "reference.bin", INDEX):
        for entry in catalogue(path):
            number = entry["test"]["id"]
            assert number not in available, f"Duplicated replay #{number}"
            available[number] = (path, entry)
    records = {row["id"]: row for row in profiles["matches"]}
    assert len(records) == len(profiles["matches"]), "Duplicate profile match"
    files = {path.name for path in WEB.glob("*.bin")}
    ready = True
    for leg in data["matches"]:
        if leg["origin"] == "historical":
            continue
        number = leg["id"]
        if number == 308:
            # This LeWM pairing lives in the original supplemental archive.
            folder = WEB.parents[1] / "supplement"
            item = next(t for t in read(folder/"index.json")["tests"] if t["id"]==number)
            assert [item[k] for k in ("wins","draws","losses","games")] == [leg[k] for k in ("w","d","l","games")]
            assert all((folder/f"308-{i}.bin").is_file() for i in range(10))
            continue
        if number not in available:
            ready = False
            continue
        path, entry = available[number]
        test, games = entry["test"], entry["games"]
        assert test["finished"] and test["games"] == len(games) == leg["games"]
        assert [g["gameNumber"] for g in games] == list(range(1, len(games) + 1))
        assert all(g["testId"] == number for g in games)
        assert [test[k] for k in ("wins", "draws", "losses")] == [leg[k] for k in ("w", "d", "l")]
        if not all(f"{number}-{j}.bin" in files for j in range(len(games)//10)):
            ready = False
        if path != INDEX:
            continue
        raw = records.get(number)
        if raw is None:
            ready = False
            continue
        assert all(raw[k] == test[k] for k in ("dev", "base", "games", "tc")), number
        assert all(raw[k] == leg[k] for k in ("w", "d", "l", "scorePct")), number
        for side in ("devStats", "baseStats"):
            assert raw[side]["moves"] == leg[side]["moves"], number
            # The profile and standings round at different displayed precision.
            for metric in ("ms", "depth", "nodes"):
                if raw[side].get(metric) is not None:
                    assert abs(raw[side][metric] - leg[side][metric]) <= .0051, (number, side, metric)
    return ready


def apply_release_size(data):
    """Keep the match snapshot intact, and measure the public engine with its embedded weights."""
    fish = next(row for row in data["rows"] if row["name"] == "Super JEPAfish")
    with ZipFile(WEB.parent / "JEPAfish-Windows-x64.zip") as release:
        engine = release.read("JEPAfish.exe")
    networks = [(WEB.parent / "engine" / name).read_bytes()
                for name in ("JEPAfish-384.nnue", "JEPAfish-live.pred")]
    assert all(weights and weights in engine for weights in networks)
    assert round(sum(map(len, networks)) / 1e6, 5) == fish["weightMB"]
    fish["arenaPackageMB"] = fish["mb"]
    fish["engineBytes"] = len(engine)
    fish["mb"] = round(len(engine) / 1e6, 5)
    data["methods"]["size"] += (
        " For JEPAfish (Super JEPAfish), mb measures the uncompressed release file with both networks embedded."
        " arenaPackageMB records the tournament program and its separate weights."
    )


def publish_summary(data, check=False):
    """Keep the landing page lightweight and in sync with the ranked field."""
    fish = next(row for row in data["rows"] if row["name"] == "Super JEPAfish")
    info = dict(elo=fish["elo"], rank=fish["rank"], games=data["counts"]["games"],
                players=len(data["rows"]), stockfish2400=any(m["id"] == 840 for m in data["matches"]))
    info["engineBytes"] = fish["engineBytes"]
    info["ratings"] = {r["name"]: r["elo"] for r in data["rows"]}
    path = WEB.parent.parent / "arena-summary.json"
    raw = (json.dumps(info, indent=2)+"\n").encode()
    if check:
        assert path.read_bytes() == raw
    else:
        write(path, raw)


def refresh(check=False,final=False):
    source=SNAPSHOT if SNAPSHOT.exists() else DEST
    data=build(None if check else read(source)["replayCache"],extend=True)
    profiles=read(WEB/"profiles.json")
    ready=profiles_ready(data,profiles) if check or final or data["dashboardComplete"] else False
    if final:
        counts=data["counts"]
        assert data["dashboardComplete"] and counts["games"]==counts["expectedGames"]
        assert counts["expectedGames"]==100*counts["expectedPairings"]
        assert all(row["games"]==counts["gamesPerPlayerAtCompletion"] for row in data["rows"])
        assert all(m["verified"] for m in data["matches"])
        assert ready, "Waiting for the last replays or profile records"
    def payload(obj):
        return json.dumps(obj,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    raw=payload(data)
    if check:assert SNAPSHOT.read_bytes()==raw
    else:write(SNAPSHOT,raw)
    data.pop("replayCache")
    data["training"]=active_status()
    data["pilotRatings"]=estimates(data,profiles)
    assert not set(ACTIVE).intersection(data["pilotRatings"])
    apply_release_size(data)
    if check:assert TARGET.read_bytes()==payload(data)
    else:write(TARGET,payload(data))
    if data["dashboardComplete"]:
        publish_summary(data, check)
    print(time.strftime("%H:%M:%S"),data["counts"],flush=True)
    return data["dashboardComplete"] and ready

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch",action="store_true")
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--final",action="store_true")
    args=parser.parse_args()
    previous=None
    while True:
        try:
            signature=(DEST.stat().st_mtime_ns,(WEB/"profiles.json").stat().st_mtime_ns,len(list(field_trials())),len(list((DEST.parent/"judge").glob("*.verified"))),str(active_status()))
            if signature!=previous:
                complete=refresh(args.check,args.final)
                if complete and (not args.watch or (WEB/"profiles.json").stat().st_mtime_ns==signature[1]):break
                previous=signature
        except Exception:
            if not args.watch:raise
            traceback.print_exc()
        if not args.watch:break
        time.sleep(12)
