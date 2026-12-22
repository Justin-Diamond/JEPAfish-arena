"""Build the Wine worker bundle from the verified local Arena inputs."""
import argparse
import gzip
import io
import json
import tarfile
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

import arena_ltc_worker as arena
from openbench_local import ROOT, digest

DEST = arena.OUT / "cloud" / "bundle.tar.gz"
PLAYER = ROOT / "bench/ltc_cloud_play.py"


def chess_sources():
    """Expose the same chess library on Linux via PYTHONPATH=pylib."""
    package = distribution("chess")
    if package.version != "2.0.0":
        raise ValueError("Use the Arena virtual environment with chess 2.0.0")
    for rel in package.files:
        if rel.parent.as_posix() == "chess" and rel.suffix == ".py":
            yield "pylib/" + rel.as_posix(), rel.locate()
        elif rel.as_posix() == "chess-2.0.0.dist-info/licenses/LICENSE.txt":
            yield "pylib/chess/LICENSE.txt", rel.locate()


def inputs(include_player=True):
    arena.verify_core()
    files = {
        arena.ENGINE, arena.BASE, ROOT / arena.NET, arena.MODEL,
        arena.MODEL.with_suffix(".nnue.pred"), arena.BOOK,
        ROOT / "bench/arena_ltc_worker.py", ROOT / "bench/run.py",
        ROOT / "bench/openbench_local.py",
    }
    if include_player:
        files.add(PLAYER)

    internal = {}
    allowed = {".exe", ".bin", ".dll", ".nnue", ".gz"}
    if arena.FULL:
        import ltc_rivals_extra
        internal = arena.extension.internal_hashes()
        files.update(ROOT / rel for rel in internal)
        files.update(ROOT / "bench" / rel for rel in
                     ("ltc_full_field.py", "ltc_rivals_extra.py", "ltc_rivals_cpu.py"))
        arena.FIELD.update(ltc_rivals_extra.additional_field())
        allowed.update({".py", ".pt"})
    field = {}
    for name in arena.NAMES:
        # The two Stockfish entries share an executable and embedded weights.
        if name in (arena.FISH, arena.CONTROL) or (arena.FULL and name in arena.extension.INTERNAL):
            continue
        key = "Stockfish 19" if name == arena.CAPPED else name
        spec = arena.FIELD[key]
        field[key] = {k: spec[k] for k in ("exe", "options", "files")}
        if spec["exe"] not in spec["files"]:
            raise ValueError(f"Missing executable in field for {name}")
        for rel in spec["files"]:
            path = Path(rel)
            if (len(path.parts) != 2 or ".." in path.parts or path.anchor
                    or path.suffix not in allowed):
                raise ValueError(f"Unexpected rival file {rel}")
            files.add(ROOT / ".rivals" / path)

    reference = json.loads((ROOT / "runs/match-632.json").read_bytes())
    manifests = {
        "bench/field.json": field,
        "runs/match-632.json": {k: reference[k] for k in ("sha256", "openings")},
    }
    if arena.FULL:
        manifests["runs/match-632.json"]["internal"] = internal
    for name, data in manifests.items():
        yield name, io.BytesIO(json.dumps(data, indent=2).encode())
    sources = dict(chess_sources())
    if not {"pylib/chess/__init__.py", "pylib/chess/engine.py", "pylib/chess/LICENSE.txt"} <= sources.keys():
        raise ValueError("Incomplete chess installation")
    sources.update((path.relative_to(ROOT).as_posix(), path) for path in sorted(files))
    if arena.FULL:
        for name, path in ltc_rivals_extra.additional_sources():
            if (Path(name).anchor or ".." in Path(name).parts or name in manifests
                    or sources.setdefault(name, path) != path):
                raise ValueError(f"Invalid additional source: {name}")
    for name, path in sources.items():
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError(f"Expected a regular file at {path}")
        with path.open("rb") as stream:
            yield name, stream


def pack(include_player=True):
    DEST.parent.mkdir(parents=True, exist_ok=True)
    sizes = {}
    with TemporaryDirectory(dir=DEST.parent) as temp:
        bundle = Path(temp) / DEST.name
        # Fixed metadata keeps the archive reproducible and omits owner names.
        with gzip.GzipFile(bundle, "wb", compresslevel=3, mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
            for name, stream in inputs(include_player):
                info = tarfile.TarInfo(name)
                info.mode = 0o755 if name.endswith(".exe") else 0o644
                info.size = sizes[name] = stream.seek(0, io.SEEK_END)
                stream.seek(0)
                archive.addfile(info, stream)
                print(f"{info.size:>12,}  {name}", flush=True)
        bundle.replace(DEST)
    print(f"{len(sizes)} files, {sum(sizes.values()):,} bytes uncompressed")
    print(f"{DEST.stat().st_size:,} bytes compressed in {DEST.relative_to(ROOT)}")
    print(f"SHA256 {digest(DEST)}")
    if not include_player:
        print("Copy bench/ltc_cloud_play.py separately before starting the worker.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-player", action="store_true",
                        help="Stage the engines first, then copy bench/ltc_cloud_play.py separately")
    pack(not parser.parse_args().without_player)
