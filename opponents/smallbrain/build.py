"""Rebuild JEPAfish Arena's single-thread Smallbrain 7 browser port with Zig 0.14.1."""
# SPDX-License-Identifier: GPL-3.0-only
# Browser modifications by JEPAfish Arena, December 2026.
import hashlib
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "smallbrain-7.tgz"
NET = "nn-dfb6dafd17fab88-380.nnue"
ZIG = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else "zig"

# One worker owns one Search object, replacing only the UCI thread pool.
POOL = """
#pragma once
#include "search.h"
struct ThreadPool {
    std::atomic_bool stop{false};
    Search search;
    uint64_t getNodes() { return search.nodes; }
    uint64_t getTbHits() { return 0; }
};
"""
MAIN = """
#include <memory>
#include <cmath>
#include "thread.h"
#include "helper.cpp"
#include "nnue.cpp"
#include "board.cpp"
#include "evaluation.cpp"
#include "movegen.cpp"
#include "tt.cpp"
// A negative draw means normal play. Only Root nodes use the second exclusion.
static double openingDraw = -1;
static Move alsoExclude = NO_MOVE;
#include "search.cpp"

TranspositionTable TTable{};
ThreadPool Threads;
static char input[16384];
extern "C" char* inputBuffer() { return input; }
extern "C" unsigned char* weights() { return gEvalData; }
extern "C" void setup() {
    NNUE::init("");
    init_reductions();
}
extern "C" void think(int ms, int nodes, double draw) {
    openingDraw = draw;
    auto &s = Threads.search;
    std::istringstream stream(input);
    std::string fen, move;
    std::getline(stream, fen);
    s.board.applyFen(fen, false);
    while (stream >> move) s.board.makeMove<false>(convertUciToMove(s.board, move));
    s.board.accumulate();
    Threads.stop = false;
    s.nodes = s.tbhits = 0;
    s.consthist.reset();
    s.history.reset();
    s.counters.reset();
    s.killerMoves.reset();
    s.limit = {};
    s.limit.depth = MAX_PLY - 1;
    s.limit.nodes = nodes;
    if (!nodes) s.limit.time.maximum = s.limit.time.optimum = ms;
    s.startThinking();
}
"""


# Reuse the searcher's exclusion mechanism. Only a fully searched move can
# enter the draw. A root fail-low is a bound, so it never becomes a candidate.
VARIATION = """
    if (openingDraw >= 0 && depth >= 2 && std::abs(result) < 30000) {
        struct Line { Table<Move, MAX_PLY> pv; int length, score, weight; };
        Line lines[3];
        lines[0] = {pvTable[0], pvLength[0], result, 0};
        const int floor = result - 21;
        int count = 1, best = 0;
        ss->excludedMove = pvTable[0][0];
        while (count < 3) {
            const int score = absearch<Root>(depth, floor, VALUE_INFINITE, ss);
            if (Threads.stop.load() || (limit.nodes && nodes >= limit.nodes) ||
                score <= floor || !pvLength[0]) break;
            if (score > lines[best].score) best = count;
            lines[count++] = {pvTable[0], pvLength[0], score, 0};
            alsoExclude = pvTable[0][0];
        }
        ss->excludedMove = alsoExclude = NO_MOVE;
        if (Threads.stop.load() || (limit.nodes && nodes >= limit.nodes)) return 0;
        // Each alternative receives up to half the best line's weight.
        int total = 0;
        for (int i = 0; i < count; ++i) {
            int gap = lines[best].score - lines[i].score;
            lines[i].weight = i == best ? 42 : std::max(0, 21 - gap);
            total += lines[i].weight;
        }
        int ticket = int(openingDraw * total);
        for (int i = 0; i < count; ++i) {
            if ((ticket -= lines[i].weight) >= 0) continue;
            pvTable[0] = lines[i].pv;
            pvLength[0] = lines[i].length;
            result = lines[i].score;
            break;
        }
    }
"""


def build(src):
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != "21d7a27f6d11804b7a22c7fb198ac0465a9940ffde872c43c1f7f427466b0d3a":
        raise ValueError("Wrong Smallbrain 7.0.0 archive")
    with tarfile.open(ARCHIVE) as tar:
        for entry in tar:
            parts = entry.name.split("/")
            if entry.isfile() and len(parts) == 3 and parts[1] == "src":
                (src / parts[2]).write_bytes(tar.extractfile(entry).read())
    if (src / NET).read_bytes() != (HERE / NET).read_bytes():
        raise ValueError("Weights must match the tagged release")
    def patch(name, change):
        path = src / name
        path.write_text(change(path.read_text("utf8")), encoding="utf8")
    # WebAssembly loads the source release's NNUE from local memory.
    patch("nnue.cpp", lambda s: s[:s.index("#define INCBIN")] +
          "static unsigned char gEvalData[789508];\n" + s[s.index("int16_t inputWeights"):s.index("    FILE *f")] +
          "    {\n" + s[s.index("        int memoryIndex"):])
    patch("search.h", lambda s: "#pragma once\n" + s[s.index('#include "board.h"'):])
    patch("search.cpp", lambda s: s[:s.index("Score Search::probeWDL()")] +
          "Score Search::probeWDL(){return VALUE_NONE;}\nMove Search::probeDTZ(){return NO_MOVE;}\n")
    patch("search.cpp", lambda s: s.replace("if (move == excludedMove)",
          "if (move == excludedMove || (RootNode && move == alsoExclude))").replace(
          "    if (id == 0 && normalSearch)", VARIATION + "    if (id == 0 && normalSearch)", 1))
    # entries.size() is 32 bits on wasm32. Preserve native multiply-high indexing.
    patch("tt.cpp", lambda s: s.replace("(uint32_t)key * entries.size()", "uint64_t(uint32_t(key)) * entries.size()"))
    (src / "thread.h").write_text(POOL, encoding="utf8")
    (src / "web.cpp").write_text(MAIN, encoding="utf8")
    subprocess.run([ZIG, "c++", "-target", "wasm32-wasi", "-mexec-model=reactor",
                    "-std=c++17", "-O3", "-DNDEBUG", "-fno-exceptions", "-msimd128", "-s",
                    "-Wl,-z,stack-size=8388608", "-Wl,--export=setup", "-Wl,--export=inputBuffer",
                    "-Wl,--export=weights", "-Wl,--export=think", "web.cpp",
                    "-o", HERE / "smallbrain.wasm"], cwd=src, check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="smallbrain-") as folder:
        build(Path(folder))
