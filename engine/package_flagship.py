"""Build and verify the self-contained JEPAfish Windows x64 UCI release.

Run .venv/Scripts/python.exe -B engine/package_flagship.py from the repository.
The shared generator in super384.py remains the source of the Arena search.
"""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from super384 import HERE, ROOT, NET, PRED, build, change, weights

ZIG = HERE / ".compiler/ziglang"
PUBLIC = ROOT / "public"
PACKAGE = PUBLIC / "JEPAfish-Windows-x64.zip"
SOURCE = PUBLIC / "JEPAfish-Engine-Source.zip"
FLAGS = [
    "c++", "-std=c++17", "-O3", "-DNDEBUG", "-march=haswell",
    "-ffp-contract=fast", "-fno-math-errno", "-fno-trapping-math",
    "-DJEPA_WIDTH384", "-s", "main.cpp", "-o", "JEPAfish.exe",
]

# Clang embeds the two original binary files verbatim in the read-only data
# section. There is no model path, working directory or installer to configure.
START = r'''extern "C" const unsigned char evalData[], predictionData[];
asm(".section .rdata,\"dr\"\n"
    ".balign 32\n.globl evalData\nevalData:\n.incbin \"live.nnue\"\n"
    ".balign 32\n.globl predictionData\npredictionData:\n.incbin \"live.nnue.pred\"\n.text\n");

int main() {
    static_assert(sizeof(Network)==604452 && sizeof(Predictor)==198400);
    net=make_unique<Network>();
    pred=make_unique<Predictor[]>(1);
    std::memcpy(net.get(),evalData,sizeof(Network));
    std::memcpy(pred.get(),predictionData,sizeof(Predictor));
    engine.mode=SUPER;
    engine.resize(16);
    if (_isatty(_fileno(stdin))) {
        cout << "JEPAfish is ready. Add this UCI engine to a chess GUI for a board.\n"
             << "To try it here, enter these commands one at a time.\n\n"
             << "  uci\n  isready\n  position startpos\n  go depth 6\n\n"
             << "Type quit to exit.\n" << endl;
    }
'''

UCI = r'''                cout<<"id name JEPAfish\nid author JEPAfish contributors\n"
                      "option name Hash type spin default 16 min 1 max 512\n"
                      "option name Threads type spin default 1 min 1 max 1\n"
                      "uciok"<<endl;
'''


def section(text, start, stop, replacement):
    i = text.index(start)
    j = text.index(stop, i)
    return text[:i] + replacement + text[j:]


def compile_release(folder):
    """Keep the generated search, position parser and time management identical."""
    build(folder)
    search = folder / "search.hpp"
    src = change(search.read_text(encoding="utf8"), '"fixed","super"', '"fixed","JEPAfish"')
    search.write_text(src, encoding="utf8", newline="\n")
    main = folder / "main.cpp"
    src = main.read_text(encoding="utf8")
    src = section(src, "#if !defined(JEPA_ARENA)", "#include <thread>",
                  "#include <cstring>\n#include <cstdio>\n#include <io.h>\n")
    src = section(src, '    if(k=="Model"', "Limits limits(",
                  '    if(k=="Hash") engine.resize(clamp(stoi(v),1,512));\n}\n')
    src = section(src, "int main(", "    thread worker;", START)
    src = section(src, '#ifdef JEPA_CONV', '            } else if(cmd=="ucinewgame")', UCI)
    src = section(src, '#if !defined(JEPA_ARENA)', '            }\n        } catch', "")
    src = change(src, '    if(worker.joinable()) worker.join();',
                 '    engine.stop=true;\n    if(worker.joinable()) worker.join();')
    main.write_text(src, encoding="utf8", newline="\n")
    for path in (NET, PRED):
        shutil.copyfile(path, folder / path.name)
    subprocess.run([ZIG / "zig.exe", *FLAGS], cwd=folder, check=True)


def readme():
    return """JEPAfish for Windows x64
========================

Extract this ZIP, then add JEPAfish.exe as a UCI engine in your chess GUI.
No installer, network connection, Python runtime or separate model file is
needed. You can move the executable on its own. Double-clicking it opens
a text console with sample commands. For a graphical board, visit
https://justin-diamond.github.io/JEPAfish/?play=1

Use a 64-bit Intel or AMD processor with the Haswell instruction set,
including AVX2, BMI2 and FMA. This build uses one CPU thread and defaults
to a 16 MiB hash table. Hash can be set from 1 to 512 MiB in a GUI.
The executable is unsigned.

This is the million-game JEPAfish from the current Arena. The evaluator
combines a learned value with material and piece placement. A single
four-ply prediction guides the initial score window for alpha-beta search.
The evaluator and predictor have 197,633 learned parameters in total.

Try the engine in a terminal
----------------------------
Run .\\JEPAfish.exe and enter one command per line.

uci
isready
ucinewgame
position startpos moves e2e4 e7e5
go nodes 8000

Wait for bestmove, then type quit. A GUI handles these commands for you.

Rebuild
-------
Download https://justin-diamond.github.io/JEPAfish/JEPAfish-Engine-Source.zip
The source directory contains the exact sources and copies of both weight
files used to build the executable. From that directory on Windows x64,
use Zig 0.14.1 with the following command.

zig """ + " ".join(FLAGS) + """

Credit and reuse
----------------
JEPAfish by Justin Diamond and JEPAfish contributors
https://github.com/Justin-Diamond/JEPAfish

Personal use, education, research and other noncommercial use are free
under LICENSE. Keep LICENSE with each copy. When sharing or hosting, credit
"JEPAfish by Justin Diamond".

Commercial use requires a separate written license in advance, including
offering JEPAfish on a commercial chess platform even as a free feature.
Contact Justin Diamond at justindiamondhq@gmail.com to request terms.

Previously granted rights and third-party licenses are unchanged. See
licenses/ in the Windows ZIP and source/vendor/LICENSE in the source ZIP.
"""


def write_entry(archive, name, data):
    # Identical payloads should produce identical archives regardless of file mtimes.
    entry = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
    entry.create_system = 0
    archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def write_package(folder, archive, source):
    lib = ZIG / "lib"
    mingw = lib / "libc/mingw"
    files = {
        "JEPAfish.exe": folder / "JEPAfish.exe",
        "LICENSE": ROOT / "LICENSE",
        "licenses/chess-library.txt": HERE / "vendor/LICENSE",
        "licenses/zig.txt": ZIG / "LICENSE",
        "licenses/mingw-w64.txt": mingw / "COPYING",
        **{f"licenses/{name}.txt": lib / name / "LICENSE.TXT"
           for name in ("libcxx", "libcxxabi", "libunwind")},

    }
    instructions = readme().replace("\n", "\r\n")
    with ZipFile(archive, "w") as z:
        for name, path in files.items():
            write_entry(z, name, path.read_bytes())
        thread = (mingw / "winpthreads/thread.c").read_text(encoding="utf8")
        write_entry(z, "licenses/winpthreads.txt", thread.split("*/", 1)[0].removeprefix("/*").strip() + "\n")
        write_entry(z, "README.txt", instructions)

    with ZipFile(source, "w") as src:
        for name in ("main.cpp", "nnue.hpp", "search.hpp", "vendor/chess.hpp", NET.name, PRED.name):
            write_entry(src, "source/"+name, (folder/name).read_bytes())
        write_entry(src, "LICENSE", (ROOT / "LICENSE").read_bytes())
        write_entry(src, "source/vendor/LICENSE", (HERE / "vendor/LICENSE").read_bytes())
        write_entry(src, "README.txt", instructions)


def main():
    from test_flagship_release import verify
    if not __debug__:
        raise RuntimeError("Release verification requires assertions")
    weights()
    with TemporaryDirectory(dir=HERE, prefix="flagship-build-") as work:
        folder = Path(work)
        compile_release(folder)
        package = folder / PACKAGE.name
        source = folder / SOURCE.name
        write_package(folder, package, source)
        verify(package)
        digest = sha256(package.read_bytes()).hexdigest()
        checksum = package.with_suffix(".sha256")
        checksum.write_text(f"{digest}  {PACKAGE.name}\n", encoding="ascii", newline="\n")
        source.replace(SOURCE)
        package.replace(PACKAGE)
        checksum.replace(PACKAGE.with_suffix(".sha256"))
        print(PACKAGE, digest)


if __name__ == "__main__":
    main()
