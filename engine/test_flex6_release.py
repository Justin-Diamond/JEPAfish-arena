"""Validate the extracted Flex6 package against the six-ply research build.

Run .venv/Scripts/python.exe engine/test_flex6_release.py from the repository root.
"""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import chess
import chess.engine


ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "HQ-JEPA-Flex6"
FILES = {
    f"{PRODUCT}.exe": ROOT / f"engine/{PRODUCT}.exe",
    "flex6.nnue": ROOT / "models/flex6.nnue",
    "flex6.nnue.pred": ROOT / "models/flex6.nnue.pred",
    "README.md": ROOT / "engine/PLAY-FLEX6.md",
    "chess-library-LICENSE.txt": ROOT / "engine/vendor/LICENSE",
}


def positions():
    result = {}
    for line in (ROOT / "bench/confirmation50.txt").read_text().splitlines():
        board = chess.Board()
        for san in line.split("|")[1].split():
            board.push_san(san)
        result[board.fen()] = board
    assert len(result) == 50
    return list(result.values())


def horizon(board):
    captures = len(list(board.generate_legal_captures()))
    if board.is_check() or any(m.promotion for m in board.legal_moves) or captures >= 4:
        return 4
    return 6 if captures else 8


def run(exe, boards, research=False, engine_name="HQ-JEPA Flex6", model_name="flex6.nnue"):
    # Use a working directory separate from the executable and its weights.
    uci = chess.engine.SimpleEngine.popen_uci(str(exe), cwd=str(ROOT))
    try:
        if research:
            uci.configure({"Model": str(ROOT / "models" / model_name)})
        else:
            assert uci.id["name"] == engine_name
            assert Path(uci.options["Model"].default) == exe.parent / model_name
            assert uci.options["Mode"].default == "foresight"
            assert "guided" in uci.options["Mode"].var
        readings = {}
        for mode in ("foresight", "guided"):
            if research or mode != "foresight":
                uci.configure({"Mode": mode})
            for board in boards:
                result = uci.play(
                    board, chess.engine.Limit(nodes=8000), game=object(),
                    info=chess.engine.INFO_ALL,
                )
                info = result.info
                data = json.loads(info["string"].removeprefix("jepa "))
                assert result.move in board.legal_moves and result.move == info["pv"][0]
                assert data["mode"] == mode and data["horizon"] == horizon(board)
                assert len(data["current"]) == len(data["forecast"]) == 4
                assert data["predictions"] == board.legal_moves.count()
                assert ("forecastDeltaCp" in data) == (mode == "foresight")
                if research:
                    data.pop("blendCp")  # This diagnostic is research-only.
                readings[mode, board.fen()] = (
                    result.move, info["score"], info["pv"], info["depth"],
                    info["seldepth"], info["nodes"], data,
                )
        return readings
    finally:
        uci.quit()


def main():
    boards = positions()
    counts = Counter(map(horizon, boards))
    assert set(counts) == {4, 6, 8}
    archive = ROOT / f"release/{PRODUCT}.zip"
    with TemporaryDirectory(prefix="JEPA Flex6 test ") as folder, ZipFile(archive) as package:
        assert sorted(package.namelist()) == sorted(FILES)
        for name, original in FILES.items():
            assert package.read(name) == original.read_bytes(), name
            package.extract(name, folder)
        exe = Path(folder) / f"{PRODUCT}.exe"
        actual = run(exe, boards)
        expected = run(ROOT / "engine/jepa.exe", boards, research=True)
        assert actual.keys() == expected.keys()
        for key, reading in expected.items():
            assert actual[key] == reading, (key, actual[key], reading)
        runtime = sum((Path(folder)/f).stat().st_size for f in FILES if f.endswith((".exe", ".nnue", ".pred")))
        print(f"{len(boards)} positions per mode at 8,000 nodes, {len(actual)} exact matches.")
        print(f"Positions by horizon per mode: {dict(sorted(counts.items()))}")
        print(f"ZIP {archive.stat().st_size:,} bytes, EXE {exe.stat().st_size:,} bytes, EXE + weights {runtime:,} bytes.")


if __name__ == "__main__":
    main()
