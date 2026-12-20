"""Probe one Windows UCI process at a time. No matches or game records are created."""

import argparse
from hashlib import sha256
import json
import os
from types import SimpleNamespace

import chess
import chess.engine

from championship import CANDIDATE, FIELD, OPTIONS, ROOT
from speed import memory


BOOK = ROOT / "bench/confirmation50.txt"
PORTABLE = ROOT / "release/JEPAfish-v1/JEPAfish-v1.exe"
TARGET = ROOT / "runs/memory.json"
POSITIONS = 8
TIME_MS = 20


def positions():
    result = []
    for line in BOOK.read_text(encoding="utf-8-sig").splitlines()[:POSITIONS]:
        board = chess.Board()
        for san in line.split("|")[1].split():
            board.push_san(san)
        result.append(board)
    if len({b.fen() for b in result}) != POSITIONS:
        raise ValueError("Expected eight distinct probe positions")
    return result


def measure(name, path, boards):
    exe = path.resolve(strict=True)
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    uci = chess.engine.SimpleEngine.popen_uci(str(exe), cwd=str(exe.parent), env=env, timeout=15)
    try:
        config = {k: v for k, v in (("Threads", 1), ("Hash", 16), ("OwnBook", False),
                                   ("Position learning", False)) if k in uci.options}
        for item in OPTIONS.get(name, []):
            key, value = item.split("=", 1)
            config[key] = uci.options[key].parse(value)
        if name == "Benchmark NNUE":
            config.update(Model=str(ROOT / "models" / (PLAYERS[name][0]+".nnue")), Mode="tuned")
        if name == CANDIDATE and uci.options["Mode"].default != "foresight":
            raise ValueError("The portable candidate must default to foresight")
        uci.configure(config)
        uci.ping()
        for board in boards:
            result = uci.play(
                board, chess.engine.Limit(time=TIME_MS / 1000), game=object(),
                info=chess.engine.INFO_ALL,
            )
            if result.move not in board.legal_moves:
                raise RuntimeError(f"Illegal move {result.move}")
            if name == CANDIDATE:
                report = json.loads(result.info["string"].removeprefix("jepa "))
                if report["mode"] != "foresight" or report["horizon"] not in (4, 6, 8):
                    raise RuntimeError("Unexpected candidate telemetry")
        pid = uci.transport.get_pid()
        usage = memory({name: SimpleNamespace(pid=pid)})[pid]
        peak = usage["peak_working_set_bytes"]
        if peak < usage["working_set_bytes"] or peak <= 0:
            raise RuntimeError("Invalid Windows memory counter")
        print(name, peak, "bytes", config, flush=True)
        return round(peak / 1048576, 3)
    finally:
        try:
            uci.quit()
        finally:
            uci.close()


def main():
    if os.name != "nt":
        raise SystemExit("This probe requires Windows PeakWorkingSet64")
    boards = positions()
    players = {CANDIDATE: PORTABLE, **{
        name: ROOT / ".rivals" / path for name, path in FIELD.items()
        if name != "ChessJEPA Difference"
    }}
    if CANDIDATE == "JEPAfish":
        players["Benchmark NNUE"] = ROOT / "engine/jepa.exe"
    results, skipped = {}, {}
    print("Candidate SHA-256", sha256(PORTABLE.read_bytes()).hexdigest())
    print("Book SHA-256", sha256(BOOK.read_bytes()).hexdigest())
    for name, path in players.items():
        try:
            results[name] = measure(name, path, boards)
        except Exception as exc:
            skipped[name] = repr(exc)
            print("Skipped", name, repr(exc), flush=True)
    if not results:
        raise SystemExit("No valid memory measurements")
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print("Measured", len(results), "engines. Omitted", skipped)
    return bool(skipped)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expanded", action="store_true")
    if parser.parse_args().expanded:
        from expanded import PLAYERS, STUDY
        CANDIDATE = "JEPAfish"
        TARGET = ROOT / f"runs/{STUDY}-memory.json"
    raise SystemExit(main())
