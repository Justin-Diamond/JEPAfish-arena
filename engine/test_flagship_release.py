"""Run python -B engine/test_flagship_release.py to check the published ZIP."""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import chess
import chess.engine

from super384 import CASES, EXE, HERE, NET, PRED, ROOT, weights
from test_flex6_release import positions

PUBLIC = ROOT / "public"
ARCHIVE = PUBLIC / "JEPAfish-Windows-x64.zip"


def read(engine, board, limit):
    result = engine.play(board, limit, game=object(), info=chess.engine.INFO_ALL)
    info = result.info
    extra = json.loads(info["string"].removeprefix("jepa "))
    assert extra.pop("mode") == ("JEPAfish" if engine.id["name"] == "JEPAfish" else "super")
    assert result.move in board.legal_moves and result.move == info["pv"][0]
    assert extra["predictions"] == 1 and extra["horizon"] == 4
    assert extra["windowCp"] in (20, 40, 60)
    return (result.move, info["score"], info["pv"], info["depth"],
            info["seldepth"], info["nodes"], extra)


def verify(archive):
    if not __debug__:
        raise RuntimeError("Release verification requires assertions")
    weights()
    with TemporaryDirectory(dir=HERE, prefix="JEPAfish test ") as work, ZipFile(archive) as z, ZipFile(archive.with_name("JEPAfish-Engine-Source.zip")) as src:
        assert z.testzip() is None
        assert len(z.namelist()) == len(set(z.namelist()))
        assert {"README.txt","JEPAfish.exe","licenses/zig.txt"} <= set(z.namelist())
        assert not any(name.startswith("source/") or name.lower().endswith((".png",".jpg",".svg",".nnue",".pred",".ico")) for name in z.namelist())
        assert {"source/main.cpp", "source/nnue.hpp","source/search.hpp"} <= set(src.namelist())
        assert src.testzip() is None
        assert z.read("LICENSE") == (ROOT / "LICENSE").read_bytes()
        assert z.read("licenses/chess-library.txt") == (HERE / "vendor/LICENSE").read_bytes()
        assert src.read("source/vendor/chess.hpp") == (HERE / "vendor/chess.hpp").read_bytes()
        binary = z.read("JEPAfish.exe")
        assert binary.startswith(b"MZ")
        for path, deployed in [(NET, "JEPAfish-384.nnue"), (PRED, "JEPAfish-live.pred")]:
            data = path.read_bytes()
            assert data == src.read("source/" + path.name) == (PUBLIC / "engine" / deployed).read_bytes()
            assert binary.count(data) == 1

        # Extract only the executable, move it to a Unicode path and launch from
        # an unrelated empty directory. No default weights can come from disk.
        folder = Path(work)
        home = folder / "Analyse échecs"
        home.mkdir()
        exe = home / "JEPAfish.exe"
        exe.write_bytes(binary)
        cwd = folder / "working directory"
        cwd.mkdir()
        assert not list(cwd.iterdir())
        boards = [chess.Board(fen) for fen in CASES] + [
            chess.Board("6k1/rpp3p1/2nbp2p/1Q1N4/p1RP4/P6q/1P1B1P2/4R1K1 b - - 0 26"),
        ]
        # Include the seven documented decisions where JEPA altered the move.
        examples = json.loads((ROOT / "window-examples.json").read_bytes())
        boards.extend(chess.Board(case["fen"]) for case in examples)
        windows = Counter()
        opening = positions()
        assert not set(b.fen() for b in boards).intersection(b.fen() for b in opening)
        checks = 0
        with ExitStack() as processes:
            release = chess.engine.SimpleEngine.popen_uci(str(exe), cwd=cwd)
            processes.callback(release.quit)
            reference = chess.engine.SimpleEngine.popen_uci(str(EXE), cwd=cwd)
            processes.callback(reference.quit)
            assert release.id["name"] == "JEPAfish"
            assert set(release.options) == {"Hash", "Threads"}
            assert release.options["Hash"].default == 16
            assert release.options["Threads"].default == 1
            reference.configure({"Mode": "super", "Model": str(NET)})
            for limit, subset in [(chess.engine.Limit(nodes=8000), opening + boards),
                                  (chess.engine.Limit(depth=5), boards)]:
                for board in subset:
                    actual = read(release, board, limit)
                    expected = read(reference, board, limit)
                    assert actual == expected, (board.fen(), actual, expected)
                    windows[actual[-1]["windowCp"]] += 1
                    checks += 1
            assert set(windows) == {20, 40, 60}, windows
            release.configure({"Hash": 4})
            board = chess.Board()
            board.push_san("e4")
            board.push_san("e5")
            release.ping()
            assert release.play(board, chess.engine.Limit(time=.05)).move in board.legal_moves
        print(f"Exact matches: {checks} ({len(opening)+len(boards)} at 8,000 nodes, "
              f"{len(boards)} at depth 5). Windows: {dict(sorted(windows.items()))}.")
        print(f"ZIP: {archive.stat().st_size:,} bytes. Standalone EXE: {len(binary):,} bytes.")
        print("Executable SHA-256:", sha256(binary).hexdigest())


if __name__ == "__main__":
    expected = sha256(ARCHIVE.read_bytes()).hexdigest() + "  " + ARCHIVE.name
    assert ARCHIVE.with_suffix(".sha256").read_text(encoding="ascii").strip() == expected
    verify(ARCHIVE)
