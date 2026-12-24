"""Build a self-contained UCI player for each validated seed-42 checkpoint."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEIGHTS = {
    "JEPAminnow": "52b3f3aade839a8934eabd83845c0bceb1a5759a5822d4e3e911158c82492f83",
    "NNUEminnow": "7016e65acd30cfc013bd00e5cdc2950fda2ae4f7bf937d38f58c08d38ad648fe",
}


def build():
    dest = ROOT / "runs" / "minnow"
    dest.mkdir(parents=True, exist_ok=True)
    for name, sha in WEIGHTS.items():
        raw = (ROOT / "public" / "minnow" / (name + ".nnue")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"Unexpected weights for {name}")
        with tempfile.TemporaryDirectory() as folder:
            lines = [",".join(map(str, raw[i:i+32])) for i in range(0, len(raw), 32)]
            (Path(folder) / "weights.inc").write_text(
                f'constexpr char playerName[] = "{name}";\n'
                'constexpr unsigned char weights[] = {\n' + ',\n'.join(lines) + '\n};\n')
            subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-O3",
                            "-DNDEBUG", "-mavx2", "-mfma", "-mbmi2", "-pthread",
                            "-I", folder, str(HERE/"main.cpp"), "-o", str(dest/name)], check=True)


if __name__ == "__main__":
    build()
