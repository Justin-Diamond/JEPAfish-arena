"""Reproduce the single-threaded ChessDux UCI opponent from a pinned checkpoint."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / ".rivals/chessgpt"
EXE = OUT / ("chessgpt.exe" if sys.platform == "win32" else "chessgpt")
WEIGHTS = OUT / "chessgpt.bin"
REV = "ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785"
URL = f"https://huggingface.co/LLM-course/ChessDux/resolve/{REV}/"
FILES = {
    "config.json": "77cd3c9d89bb1f5926fd1635ad7c9b767804941f8e52e9e21a842f0723d57537",
    "vocab.json": "e0bbd3784b624fd62b8dde10f5cf3a1be2ce4b0c28360f24dfe803afb32dcb4f",
    "model.safetensors": "d3974e6c31c2a539068757d26a4f62a30e2dbc1c2748e72bb3ffb87cd704b293",
}


def source(name, offline=True):
    path = OUT / "dux" / name
    if path.exists():
        data = path.read_bytes()
    elif offline:
        raise FileNotFoundError(f"Missing {path}. Run bench/chessgpt/build.py online once.")
    else:
        with urlopen(URL + name, timeout=90) as response:
            data = response.read(2_000_000)
    if hashlib.sha256(data).hexdigest() != FILES[name]:
        raise ValueError(f"{name} failed its SHA-256 check")
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use the already verified cache")
    parser.add_argument("--zig", help="Path to the Zig compiler")
    args = parser.parse_args()
    binary = source("model.safetensors", args.offline)
    config = json.loads(source("config.json", args.offline))
    vocab = json.loads(source("vocab.json", args.offline))
    # The native adapter derives token IDs directly from this exact ordering.
    tokens = ["[PAD]", "[BOS]", "[EOS]", "[UNK]"]
    tokens.extend(c + p for c in "WB" for p in "PNBRQK")
    tokens.extend(f"{f}{r}_{suffix}" for suffix in "ft" for f in "abcdefgh" for r in "12345678")
    tokens.extend("qrbn")
    if vocab != {token: i for i, token in enumerate(tokens)} or config["vocab_size"] != len(tokens):
        raise ValueError("Unexpected ChessDux vocabulary")
    size = int.from_bytes(binary[:8], "little")
    tensors = json.loads(binary[8:8 + size])
    del tensors["__metadata__"]
    if size != 4320 or len(tensors) != 52 or len(binary) - (8 + size) != 424_512 * 4:
        raise ValueError("Unexpected ChessDux checkpoint layout")
    if any(t["dtype"] != "F32" for t in tensors.values()):
        raise ValueError("Expected only float32 weights")

    zig_local = ROOT / "engine/.compiler/ziglang/zig.exe"
    zig = args.zig or (str(zig_local) if zig_local.exists() else shutil.which("zig"))
    if not zig:
        parser.error("Pass --zig PATH or install Zig on PATH")
    subprocess.run([zig, "c++", "-std=c++17", "-O3", "-DNDEBUG", "-march=haswell",
                    "-ffp-contract=fast", "-fno-math-errno", "-fno-trapping-math", "-s",
                    "-Iengine", "bench/chessgpt/main.cpp", "-o", str(EXE.relative_to(ROOT))],
                   cwd=ROOT, check=True)
    # Keep the original file byte-for-byte. The arena hashes the .bin beside the executable.
    WEIGHTS.write_bytes(binary)
    for path in (EXE, WEIGHTS):
        print(path.name, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
