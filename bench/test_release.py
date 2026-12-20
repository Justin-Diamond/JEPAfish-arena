"""Prove the standalone default and optional-forecast builds match the arena."""

import json
import tempfile
from pathlib import Path
from zipfile import ZipFile

import chess
import chess.engine

ROOT = Path(__file__).resolve().parents[1]


def collect(exe, forecasts, research=False):
    uci = chess.engine.SimpleEngine.popen_uci(str(exe.resolve()))
    try:
        if research:
            uci.configure({"Mode": "tuned", "Model": str(ROOT / "models/arena.nnue")})
        else:
            assert uci.options["Mode"].default == "tuned"
        readings = []
        for line in (ROOT / "bench/combined.txt").read_text().splitlines()[::6]:
            b = chess.Board()
            for san in line.split("|")[1].split():
                b.push_san(san)
            r = uci.play(
                b, chess.engine.Limit(nodes=8000), game=line, info=chess.engine.INFO_ALL
            )
            data = json.loads(r.info["string"].removeprefix("jepa "))
            assert data["mode"] == "tuned" and r.move in b.legal_moves
            assert ("forecast" in data) == forecasts
            readings.append(
                (
                    r.move,
                    r.info["score"],
                    r.info["pv"],
                    r.info["depth"],
                    r.info["nodes"],
                    data["current"],
                )
            )
        return readings
    finally:
        uci.quit()


if __name__ == "__main__":
    expected = collect(ROOT / "engine/jepa.exe", True, True)
    with (
        tempfile.TemporaryDirectory(prefix="JEPA release ") as d,
        ZipFile(ROOT / "release/HQ-JEPA.zip") as package,
    ):
        for name in ("HQ-JEPA.exe", "arena.nnue"):
            package.extract(name, d)
        exe = Path(d) / "HQ-JEPA.exe"
        assert expected == collect(exe, False)
        package.extract("arena.nnue.pred", d)
        assert expected == collect(exe, True)
    print(
        f"{len(expected)} positions identical in research, standalone and standalone without forecast."
    )
