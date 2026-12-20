"""Probe JEPAfish on Windows with 16 MiB and 1 MiB startup hash tables.

Run python -B bench/flagship_cache.py to build under runs/flagship-cache and
write the measurements. Add --check to replay without replacing the results.
"""
import argparse
import json
import os
import platform
from statistics import median
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import chess.engine
import flagship_memory as original
from flagship_memory import BOOK, HASH, NODES, ROOT, digest, memory, positions

sys.path.insert(0, str(ROOT / "engine"))
import super384

STAGE = ROOT / "runs/flagship-cache"
OUT = ROOT / "public/study-data/flagship-cache.json"
PLAYER = "Super JEPAfish"  # Raw OpenBench name for the current main JEPAfish.
REPEATS = 5


def build():
    # Capture the exact generated sources and compiler flags used by the Arena.
    STAGE.mkdir(parents=True, exist_ok=True)
    with patch.object(super384, "subprocess") as capture:
        exe = super384.build(STAGE)
        command = capture.run.call_args.args[0]
    main = STAGE / "main.cpp"
    text = super384.change(main.read_text(encoding="utf8"), "engine.resize(16);", "engine.resize(1);")
    option = "option name Hash type spin default 16 min 1 max 512"
    assert text.count(option) == 2  # Both preprocessor branches.
    main.write_text(text.replace(option, option.replace("default 16", "default 1")), encoding="utf8")
    subprocess.run(command, check=True, cwd=STAGE)
    return exe


def probe(exe, startup, active, boards):
    uci = chess.engine.SimpleEngine.popen_uci(str(exe), cwd=str(exe.parent), timeout=30)
    results = []
    try:
        assert uci.options["Hash"].default == startup
        uci.configure(dict(Threads=1, Hash=active, Model=str(super384.NET), Mode="super"))
        uci.ping()
        for board in boards:
            play = uci.play(board, chess.engine.Limit(nodes=NODES), game=object(), info=chess.engine.INFO_ALL)
            info = play.info
            report = json.loads(info["string"].removeprefix("jepa "))
            assert play.move in board.legal_moves and info["nodes"] == NODES and info["depth"] > 0
            assert report["mode"] == "super" and report["predictions"] == 1 and report["horizon"] == 4
            results.append(dict(fen=board.fen(), move=play.move.uci(), depth=info["depth"],
                                nodes=info["nodes"], predictions=1, horizon=4, windowCp=report["windowCp"]))
        pid = uci.transport.get_pid()
        usage = memory({PLAYER: SimpleNamespace(pid=pid)})[pid]
    finally:
        try:
            uci.quit()
        finally:
            uci.close()
    assert usage["peak_working_set_bytes"] >= usage["working_set_bytes"] > 0 and usage["private_bytes"] > 0
    peak = round(usage["peak_working_set_bytes"] / 2**20, 3)
    print(f"Startup {startup} MiB, active {active} MiB, peak {peak:.3f} MiB")
    return dict(startupMiB=startup, activeMiB=active, exeSha256=digest(exe), results=results,
                memory=dict(peakMiB=peak, **usage))


def measure(small):
    pinned = json.loads(original.OUT.read_bytes())
    ref = pinned["models"][PLAYER]
    assert all(ref[k] == v for k, v in original.settings(PLAYER).items())
    assert (pinned["book_sha256"], pinned["nodes"], pinned["hash_mib"]) == (digest(BOOK), NODES, HASH)
    super384.weights()
    boards = positions()
    assert len(boards) == 8 and [b.fen() for b in boards] == [r["fen"] for r in ref["results"]]
    normal = probe(super384.EXE, HASH, HASH, boards)
    resized = probe(super384.EXE, HASH, 1, boards)
    compact = probe(small, 1, 1, boards)
    assert normal["results"] == ref["results"]
    assert resized["results"] == compact["results"]
    pairs = list(zip(normal["results"], compact["results"], strict=True))
    assert all(a["windowCp"] == b["windowCp"] for a, b in pairs)
    moves = sum(a["move"] == b["move"] for a, b in pairs)
    depths = sum(a["depth"] == b["depth"] for a, b in pairs)
    print(f"Same moves {moves}/8, same depths {depths}/8, original peak {ref['peakMiB']} MiB")
    return dict(engine="JEPAfish", os=platform.platform(), architecture=platform.machine(),
                match=ref["match"], parameters=197633, sha256=ref["sha256"], originalPeakMiB=ref["peakMiB"],
                book=pinned["book"], bookSha256=digest(BOOK), nodes=NODES, threads=1, positions=8,
                method="Windows PeakWorkingSet64 for a fresh native process per configuration, "
                       "measured after eight 8,000-node searches with a fresh UCI game for each position. "
                       "The compact build changes only the startup hash allocation and advertised default. "
                       "Setting Hash=1 after startup cannot undo the original 16 MiB allocation peak. "
                       "Process peaks exclude the controller, Arena and OS. These positions cannot establish "
                       "equal playing strength, hardware compatibility or minimum system RAM.",
                sameMoves=moves, sameDepths=depths, sameWindows=len(pairs),
                probes=[normal, resized, compact])


def summarize(counters):
    for item in counters:
        assert item["peakMiB"] == round(item["peak_working_set_bytes"] / 2**20, 3)
        assert item["peak_working_set_bytes"] >= item["working_set_bytes"] > 0 and item["private_bytes"] > 0
    peaks = [item["peakMiB"] for item in counters]
    return dict(medianPeakMiB=median(peaks), rangeMiB=[min(peaks), max(peaks)], launches=counters)


def collect(runs):
    assert len(runs) == REPEATS
    measurements = [[row.pop("memory") for row in run["probes"]] for run in runs]
    assert all(run == runs[0] for run in runs)
    result = runs[0]
    result["launchesPerConfiguration"] = REPEATS
    for row, counters in zip(result["probes"], zip(*measurements), strict=True):
        row["memory"] = summarize(counters)
        print("Peak MiB, median and range", row["memory"]["medianPeakMiB"], row["memory"]["rangeMiB"])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    if os.name != "nt" or not __debug__:
        raise RuntimeError("Run on Windows with assertions enabled")
    binary = build()
    result = collect([measure(binary) for _ in range(REPEATS)])
    if args.check:
        saved = json.loads(OUT.read_bytes())
        for data in (saved, result):
            for row in data["probes"]:
                summary = row.pop("memory")
                assert len(summary["launches"]) == REPEATS and summary == summarize(summary["launches"])
        assert saved == result
        print(f"Verified the inputs, builds and all {REPEATS*24} searches. Memory residency varies per launch.")
    else:
        OUT.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
