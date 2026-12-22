"""Extra CPU/Wine opponents for the complete 60+0.6 field.

Prepare locally with the original speed Arena inputs and .venv:
  python bench/ltc_lewm_export.py
  python bench/ltc_antix_export.py --verify
  python bench/ltc_rivals_extra.py --prepare

The packer includes only pinned files. Linux workers need an x86-64 Debian
13 Python 3.13, with no package installation or network access at runtime.
"""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RIVALS = ROOT / ".rivals"
EXTRA = ROOT / "runs/arena-ltc-full/extra"
WHEELS = EXTRA / "wheels"
HOST = ROOT / "bench/ltc_rivals_cpu.py"
ANTIX = "ChessJEPA Difference"
PYTHON = {"LeWM-Chess": "lewm-chess/lewm", ANTIX: "chessjepa-antix5/chessjepa-cpu"}
WINE = ("Arasan 26.1", "RubiChess 20240817", "Stormphrax 8", "ChessDux")
# Speed Chess matches 634, 646, 648, 659, 665 and the FP32 policy export from 684.
HASHES = {
    "arasan-chess-v26.1/arasanx-64-avx2.exe": "67ff0441343bd5f6b9b066593b741a9947ff0c376dc7387dbc171b084c2aa73c",
    "arasan-chess-v26.1/arasanv8-20261005.nnue": "1f98bc6c1ac615646d66d409e138225c56765ad0c1065f1ce20a22a56c631927",
    "rubichess-20240817/RubiChess-20240817_x86-64-avx2.exe": "40221431843fcb42b54dce3e0bdded952ad5902c2c412e0dfe71bbf561328ad9",
    "rubichess-20240817/nn-bc638d5ec9-20240730.nnue": "bc638d5ec9f15e5de7a4d1c32f7208e4e7cf889e566d225309915ae38a6542b5",
    "stormphrax-v8.0.0/stormphrax-8.0.0-zen2.exe": "29189c74ac1b19a5b3d79e589bf04159e1eabb79915ccf505f63879ccff0a27a",
    "chessgpt/chessgpt.exe": "ce8c3e481683830677dd5d2c97037e7824d731220f652208c358877d9ac68b6f",
    "chessgpt/chessgpt.bin": "d3974e6c31c2a539068757d26a4f62a30e2dbc1c2748e72bb3ffb87cd704b293",
    "chessjepa-antix5/chessjepa.bin": "c2ecdbf9644b1e25e473c752913d614f8edd170bd7f37166daf82bde4282baf5",
    "chessjepa-antix5/chessjepa-cpu.bin": "a13acc0d4778243d0fe7eb8fb0b5b69dd9412a0a29fec20487955de2730ab0f4",
    "lewm-chess/lewm.bin": "83a6c2d803aa8523f5536581255dcf28977ee157f181a1a131631646a7867ea1",
}
DEPENDENCIES = {
    "numpy==2.5.5": "824025655df929268bfe6b47ed91a00d14209a6f760847cf150be446829e1ce4",
    "onnxruntime==1.32.0": "02ea12a28c069ea8510093d95a7f6ff8126bfd9fc5c0d3381c03b80fb2b424ba",
    "packaging==26.4": "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2",
    "protobuf==7.37.1": "bd78ca54d30a0569dafd4230d20891906145c06a98343e83bf71b186fca81417",
    "flatbuffers==26.12.11": "d66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3",
}


def check(path, expected):
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected digest for {path}")


def additional_field():
    base = json.loads((ROOT / "bench/field.json").read_bytes())
    field = {name: base[name] for name in WINE}
    for name, rel in PYTHON.items():
        field[name] = dict(exe=rel + ".py", files=[rel + ".py", rel + ".bin"], options=[])
    # Ship the untouched ONNX graph as well for on-worker verification.
    field[ANTIX]["files"].append("chessjepa-antix5/chessjepa.bin")
    return field


def python_command(command):
    if Path(command) in (RIVALS / (rel + ".py") for rel in PYTHON.values()):
        return [sys.executable, "-I", "-B", str(command)]
    return None


def additional_sources():
    """Yield only the application code and runtime libraries of verified wheels."""
    for rel, expected in HASHES.items():
        check(RIVALS / rel, expected)
    for rel in PYTHON.values():
        if (RIVALS / (rel + ".py")).read_bytes() != HOST.read_bytes():
            raise ValueError("Stale CPU adapter, run bench/ltc_rivals_extra.py --prepare")
    yield ".rivals/chessjepa-antix5/chessjepa.py", HOST
    for name in ("ltc_antix_export.py", "ltc_lewm_export.py"):
        yield "bench/" + name, ROOT / "bench" / name
    runtime = EXTRA / "runtime"
    for library, digest in DEPENDENCIES.items():
        wheel, = WHEELS.glob(library.replace("==", "-") + "-*.whl")
        check(wheel, digest)
        with zipfile.ZipFile(wheel) as z:
            for entry in z.infolist():
                name = entry.filename
                parts = Path(name).parts
                if (entry.is_dir() or "tests" in parts or "test" in parts
                        or name.startswith(("onnxruntime/tools/", "onnxruntime/transformers/",
                                            "onnxruntime/quantization/", "onnxruntime/datasets/"))):
                    continue
                if Path(name).anchor or ".." in parts:
                    raise ValueError(f"Unsafe wheel path {name}")
                path = runtime / name
                data = z.read(entry)
                if not path.is_file() or path.read_bytes() != data:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                yield "pylib/" + name, path


def prepare():
    WHEELS.mkdir(parents=True, exist_ok=True)
    if any(not list(WHEELS.glob(lib.replace("==", "-") + "-*.whl")) for lib in DEPENDENCIES):
        subprocess.run([sys.executable, "-m", "pip", "download", "--dest", str(WHEELS),
                        "--platform", "manylinux_2_28_x86_64", "--platform", "manylinux_2_27_x86_64",
                        "--platform", "manylinux2014_x86_64", "--python-version", "313",
                        "--implementation", "cp", "--abi", "cp313", "--only-binary=:all:",
                        "--no-deps", *DEPENDENCIES], check=True)
    for rel in PYTHON.values():
        shutil.copyfile(HOST, RIVALS / (rel + ".py"))
    files = list(additional_sources())
    print(f"{len(files)} Linux runtime files checked, {sum(p.stat().st_size for _, p in files):,} bytes.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare", action="store_true", required=True)
    p.parse_args()
    prepare()
