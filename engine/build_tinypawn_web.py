"""Rebuild the two independent TinyPawn Arena WASM modules with Zig 0.14.1."""
from hashlib import sha256
from pathlib import Path
import argparse
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "public/opponents/tinypawn"
MODELS = {
    "david": "06b2283e65685de669eacff19967eadf9f04c2625e374a9853a2760072e46017",
    "goliath": "7e92022c73b86647407eebef59f2979704fb57ff8c02ad0a598997c37ce729dd",
}


def build(zig):
    for name, expected in MODELS.items():
        if sha256((WEB / f"{name}.bin").read_bytes()).hexdigest() != expected:
            raise ValueError(f"Expected the official TinyPawn v1 {name}.bin")
        sizes = [] if name == "david" else [
            "-DPAWN_D=192", "-DPAWN_L=16", "-DPAWN_H=6", "-DPAWN_HID=384",
        ]
        exports = ("reserve_weights", "start", "command")
        subprocess.run([
            zig, "cc", "-target", "wasm32-wasi", "-mexec-model=reactor",
            "-std=c11", "-O3", "-DNDEBUG", "-msimd128", "-s", *sizes,
            *(f"-Wl,--export={symbol}" for symbol in exports),
            "browser.c", "uci.c", "pawn_int8.c", "chess_pos.c",
            "-o", WEB / f"{name}.wasm",
        ], cwd=WEB / "src", check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", default=shutil.which("zig") or HERE / ".compiler/ziglang/zig.exe")
    build(parser.parse_args().zig)
