"""Measure Windows process memory for the native 384-activation finalists.

Run bench/flagship_memory.py to measure and write runs/single/flagship-memory.json.
Run bench/flagship_memory.py --check to compare hashes and settings and replay
the searches without replacing the measured Windows counters. No games are run.
"""
import argparse
from hashlib import sha256
import json
import os
import platform
from types import SimpleNamespace

import chess.engine
from memory import BOOK, positions
from speed import ROOT, memory

OUT = ROOT / "runs/single/flagship-memory.json"
NODES = 8000
HASH = 16
# The recorded Super vs Super Blind and Super vs Blind games pin both UCI
# builds, the two prediction networks and the two static evaluators.
PLAYERS = {
    "Super JEPAfish": (672, "base", "models/super384/live.nnue"),
    "Super Blind JEPAfish": (672, "dev", "models/super-blind384/live.nnue"),
    "Blind JEPAfish": (628, "base", "models/blind-jepa384-million/blind-jepa.nnue"),
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def settings(name):
    test, side, model = PLAYERS[name]
    manifest = json.loads((ROOT / f"runs/match-{test}.json").read_bytes())
    config, hashes, result = (manifest[k] for k in ("config", "sha256", "results"))
    assert result["id"] == test and result["games"] == 100 and not result["error"]
    assert result[side] == config[side + "_label"] == name and config["hash"] == HASH
    net = ROOT / model
    pred = net.with_suffix(".nnue.pred")
    live = name.startswith("Super ")
    mode = "super" if live else "tuned"
    if live:
        exe = "engine/super384.exe"
        assert config["engine"] == "super384.exe" and config[side + "_mode"] == mode
        assert hashes["engine"] == digest(ROOT / exe) and hashes[side] == digest(net)
        assert hashes[side + "_pred"] == digest(pred) and pred.stat().st_size == 49600 * 4
    else:
        exe = "engine/jepa-384.exe"
        assert config[side + "_engine"] == "jepa-384.exe"
        assert config[side + "_config"] == dict(Model="../" + model, Hash=HASH, Threads=1, Mode=mode)
        assert hashes[side] == digest(ROOT / exe) and hashes[side + "_Model"] == digest(net)
        assert side + "_Model_pred" not in hashes and not pred.exists()
    assert net.stat().st_size == 151113 * 4
    files = [exe, model] + ([model + ".pred"] if live else [])
    return dict(match=test, side=side, mode=mode, engine=exe, model=model,
                predictor=model + ".pred" if live else None,
                sha256={p: digest(ROOT / p) for p in files},
                package_bytes=sum((ROOT / p).stat().st_size for p in files))


def probe(name, boards):
    row = settings(name)
    exe = ROOT / row["engine"]
    process = chess.engine.SimpleEngine.popen_uci(str(exe), cwd=str(exe.parent), timeout=30)
    live = row["mode"] == "super"
    results = []
    try:
        process.configure(dict(Threads=1, Hash=HASH, Model=str(ROOT / row["model"]), Mode=row["mode"]))
        process.ping()
        for board in boards:
            move = process.play(board, chess.engine.Limit(nodes=NODES),
                                game=object(), info=chess.engine.INFO_ALL)
            assert move.move in board.legal_moves
            info = move.info
            report = json.loads(info["string"].removeprefix("jepa "))
            assert report["mode"] == row["mode"] and report["predictions"] == int(live)
            assert (report["current"] == [[0, 0]] * 4) == ("Blind" in name)
            assert info["nodes"] > 0 and info["depth"] > 0
            if live:
                drift = report["driftMse"]
                assert report["horizon"] == 4 and 0 <= drift <= 1
                assert report["windowCp"] == (20 if drift <= .0008 else 60 if drift >= .0028 else 40)
            results.append(dict(fen=board.fen(), move=move.move.uci(), nodes=info["nodes"],
                                depth=info["depth"], predictions=report["predictions"],
                                horizon=report.get("horizon"), windowCp=report.get("windowCp")))
        pid = process.transport.get_pid()
        row.update(memory({name: SimpleNamespace(pid=pid)})[pid])
    finally:
        try:
            process.quit()
        finally:
            process.close()
    row.update(peakMiB=round(row["peak_working_set_bytes"] / 2**20, 3),
               predictions=sum(r["predictions"] for r in results), results=results)
    return row


def verify(data):
    for name, row in data["models"].items():
        assert row["peak_working_set_bytes"] >= row["working_set_bytes"] > 0
        assert row["private_bytes"] > 0
        assert row["peakMiB"] == round(row["peak_working_set_bytes"] / 2**20, 3)
        assert row["predictions"] == (8 if row["mode"] == "super" else 0)
        print(name, row["peakMiB"], "MiB peak working set", row["predictions"], "forecasts")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    if os.name != "nt" or not __debug__:
        raise RuntimeError("Run in Windows with assertions enabled")
    boards = positions()
    assert len(boards) == 8
    summary = dict(schema=1, os=platform.platform(), architecture=platform.machine(),
                   hash_mib=HASH, nodes=NODES, threads=1, positions=len(boards),
                   book=BOOK.relative_to(ROOT).as_posix(), book_sha256=digest(BOOK),
                   method="Windows PeakWorkingSet64 after eight native UCI searches. One process at a time. "
                          "Each probe starts a fresh UCI game. The process includes a 16 MiB hash table. "
                          "The working set excludes the Python controller and Arena. This is an observed peak.",
                   models={name: probe(name, boards) for name in PLAYERS})
    verify(summary)
    if args.check:
        original = json.loads(OUT.read_bytes())
        verify(original)
        # Replay results and inputs must agree. Windows residency varies across launches.
        for data in (original, summary):
            for row in data["models"].values():
                for key in ("peakMiB", "peak_working_set_bytes", "working_set_bytes", "private_bytes"):
                    del row[key]
        assert original == summary
        print("Verified all three native configurations and 24 searches.")
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf8")
        tmp.replace(OUT)
