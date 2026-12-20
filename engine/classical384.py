"""Build Classical Benchmark. Run with --verify-only to retest the native UCI executable.

Reuse the fixed-window Super search and the rules part of the incremental
accumulator. The resulting executable has no network, predictor or weights.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import chess.engine
import super384

EXE = super384.HERE / "classical384.exe"


def part(text, first, stop):
    start = text.index(first)
    return text[start:text.index(stop, start + len(first))]


def rules(n):
    return (part(n, "constexpr int pieceValue[]", "#ifndef JEPA_WIDE") + """
struct Acc {
    int positional[2];
    void reset(const Board& board) {
        positional[0]=positional[1]=0;
        auto occ=board.occ();
        while(occ) {
            int sq=occ.pop(),p=board.at(Square(sq));
            for(int view=0;view<2;++view) positional[view]+=pieceSquare[view][p][sq];
        }
    }
""" + part(n, "    void update(const Acc&", "            const auto& src=parent.side") + """
        }
    }
};
""")


def search(s):
    # Omit the forecast branches and policy variants while keeping the
    # incremental updates, quiescence, null move, LMR and ordinary TT path.
    body = part(s, "    int search(int depth,", "    // A searchless player")
    body = body[:body.rindex("    }\n")+6]
    for start, end in [
        ("#ifndef JEPA_CONV\n        // A single head", "        auto& entry=table[key"),
        ("#ifdef JEPA_POLICY", "        for(auto m:list)"),
        ("#ifdef JEPA_POLICY", "            if (m==hash) score=32767;"),
        ("#ifndef JEPA_CONV\n            if(!ply&&reducible)", "            if (i==0) s=-search("),
        ("#ifndef JEPA_CONV\n#ifndef JEPA_PRESEARCH", "            if(s>best){best=s;choice=m;}"),
    ]:
        body = body.replace(part(body, start, end), "", 1)
    body = body.replace("mode!=LATENT && d>0", "d>0")
    iterate = part(s, "        int reached=0,score=0,stable=0;", "#ifdef JEPA_CONV")
    assert "if(d>=4 && windowCp" in iterate and "++retries;" in iterate
    return (part(s, "using Clock=", "enum Mode")
            + part(s, "struct Limits {", "#ifdef JEPA_CONV")
            + part(s, "    atomic<bool> stop", "#ifdef JEPA_POLICY")
            + part(s, "    int selective,history", "#ifndef JEPA_CONV\n    int expected")
            + part(s, "    void resize(int mb)", "#ifdef JEPA_CONV") + """
    static constexpr int windowCp=40;
    int attempts=0,retries=0,failLow=0,failHigh=0;
    bool tuned() const {return true;}
    int searchEval(int ply,bool) const {
        int cp=acc[ply].positional[board.occ().count()<14];
        return board.sideToMove() ? -cp : cp;
    }
""" + body + r"""
    void go(Limits limits) {
        start=Clock::now();
        limit=limits;
        nodes=probes=hits=selective=0;
        attempts=retries=failLow=failHigh=0;
        for(auto& a:history) for(auto& b:a) for(int& h:b) h/=2;
        Movelist root;
        movegen::legalmoves(root,board);
        if(root.empty()) {cout<<"bestmove 0000"<<endl; return;}
        acc[0].reset(board);
        Move best=root[0];
""" + iterate + r"""
        ostringstream out;
        out<<"info string jepa {\"mode\":\"classical\",\"rulesCp\":"
           <<acc[0].positional[board.occ().count()<14]
           <<",\"windowCp\":"<<windowCp<<",\"attempts\":"<<attempts
           <<",\"retries\":"<<retries<<",\"failLow\":"<<failLow<<",\"failHigh\":"<<failHigh
           <<",\"tt\":"<<(probes ? 100.0*hits/probes : 0.0)<<",\"predictions\":0}\n"
           <<"bestmove "<<uci::moveToUci(best)<<"\n";
        cout<<out.str()<<flush;
    }
};
} // namespace jepa
""")


def uci(m):
    return (part(m, "using namespace jepa;", "void option(") + r"""
void option(istringstream& in) {
    string token,k,v;
    in>>token>>k>>token>>v;
    if(k=="Hash") engine.resize(clamp(stoi(v),1,512));
    else if(k=="Mode" && v!="classical") throw invalid_argument("expected classical");
}
""" + part(m, "Limits limits(", "int main(") + "int main(){\n    engine.resize(16);\n"
            + part(m, "    thread worker;", "            if(cmd==\"uci\") {") + r"""
            if(cmd=="uci") {
                cout<<"id name Classical Benchmark\nid author JEPAfish contributors\n"
                      "option name Hash type spin default 16 min 1 max 512\n"
                      "option name Threads type spin default 1 min 1 max 1\n"
                      "option name Mode type combo default classical var classical\nuciok"<<endl;
""" + part(m, '            } else if(cmd=="ucinewgame")', '            } else if(cmd=="eval"&&net)') + r"""
            } else if(cmd=="eval"){
                engine.acc[0].reset(engine.board);
                cout<<"eval "<<engine.searchEval(0,true)<<endl;
            } else if(cmd=="children"){
                Movelist list;
                movegen::legalmoves(list,engine.board);
                engine.acc[0].reset(engine.board);
                cout<<"children";
                for(auto m:list) {
                    engine.acc[1].update(engine.acc[0],engine.board,m);
                    engine.board.makeMove(m);
                    cout<<" "<<uci::moveToUci(m)<<" "<<engine.acc[1].positional[engine.board.occ().count()<14];
                    engine.board.unmakeMove(m);
                }
                cout<<endl;
            }
""" + m[m.index("        } catch (const exception& e) {cout<<"):])


def build(tmp):
    # Collect super384's exact generated source and compile command before
    # the build step, replacing only the translation unit and output name.
    with patch.object(super384, "subprocess") as capture:
        super384.build(tmp)
        command = capture.run.call_args.args[0].copy()
    command.remove("-DJEPA_WIDTH384")
    command[-1] = EXE.name
    source = """#include "vendor/chess.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstring>
#include <iostream>
#include <sstream>
#include <thread>
#include <vector>
namespace jepa {
using namespace chess;
using namespace std;
"""
    for name, extract in (("nnue.hpp", rules), ("search.hpp", search), ("main.cpp", uci)):
        source += extract((tmp/name).read_text(encoding="utf8"))
    for token in ("net->", "pred->", "loadNetwork", "forecast(", ".embed(", "EvalFile", "nnue.hpp"):
        assert token not in source
    (tmp/"main.cpp").write_text(source, encoding="utf8")
    subprocess.run(command, cwd=tmp, check=True)
    return tmp/EXE.name


def score(board):
    cp = 0
    pcs = board.piece_map()
    for square, piece in pcs.items():
        sq = square if piece.color else chess.square_mirror(square)
        x, y = chess.square_file(sq), chess.square_rank(sq)
        c = 14-abs(2*x-7)-abs(2*y-7)
        value = [0, 100+2*y*y+c, 320+5*c, 330+2*c, 500+20*(y==6), 900, c*(4 if len(pcs)<14 else -3)]
        cp += value[piece.piece_type] * (1 if piece.color else -1)
    return cp


def verify(exe):
    boards = [chess.Board(f) for f in super384.CASES]
    import random
    rng = random.Random(701)
    for _ in range(50):
        b = chess.Board()
        for __ in range(rng.randrange(12,50)):
            if b.is_game_over():
                break
            b.push(rng.choice(sorted(b.legal_moves,key=lambda m:m.uci())))
        if not b.is_game_over():
            boards.append(b)
    boards += [chess.Board("4k3/pppppp2/8/8/8/8/PPPPPP2/4K3 w - - 0 1"),
               chess.Board("4k3/pppppp2/8/8/2p5/1P6/2PPP3/4K3 w - - 0 1"),
               chess.Board("4k3/pppppp2/8/8/2p5/1P6/2PPPP2/4K3 w - - 0 1")]
    cmd = "".join(f"position fen {b.fen()}\nchildren\n" for b in boards) + "quit\n"
    out = subprocess.run([exe], input=cmd, capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out)==len(boards)
    n = 0
    for b, line in zip(boards, out):
        tokens = line.split()
        assert b.is_valid() and tokens[0]=="children"
        values = dict(zip(tokens[1::2], map(int, tokens[2::2])))
        assert len(values)==b.legal_moves.count()
        for move in list(b.legal_moves):
            b.push(move)
            assert values[move.uci()]==score(b)
            b.pop()
            n += 1
    e = chess.engine.SimpleEngine.popen_uci(str(exe))
    attempts = retries = 0
    try:
        assert e.id["name"]=="Classical Benchmark" and set(e.options)=={"Hash","Threads","Mode"}
        e.configure({"Mode":"classical","Threads":1,"Hash":16})
        for b in boards:
            result = e.play(b, chess.engine.Limit(nodes=8000), info=chess.engine.INFO_ALL)
            data = json.loads(result.info["string"].removeprefix("jepa "))
            assert result.move in b.legal_moves and 0 < result.info["nodes"] <= 8000
            assert data["rulesCp"]==score(b) and data["mode"]=="classical"
            assert data["predictions"]==0 and data["windowCp"]==40
            assert data["retries"]==data["failLow"]+data["failHigh"]<=data["attempts"]
            assert not {"current","forecast","blendCp","neuralCp"} & data.keys()
            attempts += data["attempts"]
            retries += data["retries"]
        for depth in [3,4]:
            info = e.analyse(boards[0], chess.engine.Limit(depth=depth), info=chess.engine.INFO_ALL)
            assert json.loads(info["string"].removeprefix("jepa "))["attempts"]==depth-3
        info = e.play(boards[0], chess.engine.Limit(time=.020), info=chess.engine.INFO_ALL)
        assert info.move in boards[0].legal_moves and info.info["nodes"]>0
    finally:
        e.quit()
    print(f"{len(boards)} positions, {n} child updates, {attempts} fixed windows, {retries} retries, {exe.stat().st_size} bytes")
    assert attempts and retries


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    if parser.parse_args().verify_only:
        verify(EXE)
    else:
        with tempfile.TemporaryDirectory(prefix="classical384-") as folder:
            built = build(Path(folder))
            verify(built)
            shutil.copyfile(built, EXE)
