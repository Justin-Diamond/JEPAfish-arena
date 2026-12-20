"""Check JEPAfish v1 UCI defaults, payloads and search parity in both supported tournament modes."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from test_flex6_release import ROOT, positions, run


NAME = "JEPAfish-v1"
FILES = {
    f"{NAME}.exe": ROOT / f"engine/{NAME}.exe",
    f"{NAME}.nnue": ROOT / f"models/{NAME}.nnue",
    f"{NAME}.nnue.pred": ROOT / f"models/{NAME}.nnue.pred",
    f"{NAME}.png": ROOT / "public/jepafish.png",
    "README.md": ROOT / "engine/PLAY-JEPAFISH.md",
    "LICENSE": ROOT / "LICENSE",
    "chess-library-LICENSE.txt": ROOT / "engine/vendor/LICENSE",
}


def main():
    boards = positions()
    models = ROOT / "models"
    assert FILES[f"{NAME}.nnue"].read_bytes() == (models / "million-jepa.nnue").read_bytes()
    heads = [(models / f"million-horizon{h}.pred").read_bytes() for h in (4, 6, 8)]
    assert all(len(head) == 264448 for head in heads)
    assert FILES[f"{NAME}.nnue.pred"].read_bytes() == b"".join(heads)
    archive = ROOT / f"release/{NAME}.zip"
    with TemporaryDirectory(prefix="JEPAfish test ") as folder, ZipFile(archive) as package:
        assert sorted(package.namelist()) == sorted(FILES)
        for name, original in FILES.items():
            assert package.read(name) == original.read_bytes(), name
            package.extract(name, folder)
        assert b"flex6" not in package.read("README.md").lower()
        actual = run(Path(folder) / f"{NAME}.exe", boards, engine_name="JEPAfish v1", model_name=f"{NAME}.nnue")
        expected = run(ROOT / "engine/jepa.exe", boards, research=True, model_name=f"{NAME}.nnue")
        assert actual.keys() == expected.keys()
        for key, reading in expected.items():
            assert actual[key] == reading, (key, actual[key], reading)
        print(f"{len(boards)} positions per mode at 8,000 nodes, {len(actual)} exact matches.")
        print(f"ZIP {archive.stat().st_size:,} bytes, files {sum(p.stat().st_size for p in FILES.values()):,} bytes.")


if __name__ == "__main__":
    main()
