"""Build and check the 384 tuned control with a neural-only static score.

No other search, UCI, clock, transposition or move-ordering code changes.
Run with --check --model ../models/... from engine/ to verify more weights.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
EXE=HERE/"jepa-norules384.exe"
ORIGINAL=HERE/"jepa-384.exe"
DEFAULT="../models/named/dozen384.nnue"


def build(tmp):
    for name in ("main.cpp","nnue.hpp","project.hpp","vendor/chess.hpp"):
        (tmp/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(HERE/name,tmp/name)
    src=(HERE/"search.hpp").read_bytes()
    mark=b"        int cp=acc[ply].score(stm);"
    if src.count(mark)!=1:
        raise ValueError("Expected exactly one ordinary static-score readout")
    eol=b"\r\n" if b"\r\n" in src else b"\n"
    replacement=mark+eol+b"        if (mode==TUNED) return cp;"
    (tmp/"search.hpp").write_bytes(src.replace(mark,replacement))
    assert (tmp/"search.hpp").read_bytes().replace(replacement,mark)==src
    compiler=HERE/".compiler/ziglang/zig.exe"
    subprocess.run([compiler,"c++","-std=c++17","-O3","-DNDEBUG","-march=haswell",
                    "-ffp-contract=fast","-fno-math-errno","-fno-trapping-math",
                    "-DJEPA_WIDTH384","-s","main.cpp","-o",EXE.name],cwd=tmp,check=True)
    return tmp/EXE.name


def run(engine,model,mode,boards):
    # Same working directory and relative Model path as bench/run.py --base-engine.
    commands=["uci","setoption name Model value "+model,"setoption name Mode value "+mode,
              "setoption name Hash value 16","isready"]
    for board in boards:
        commands.extend(["ucinewgame","position fen "+board.fen(),"eval","go nodes 2000","ucinewgame"])
    out=subprocess.run([str(engine)],cwd=HERE,input="\n".join(commands+["quit",""]),
                       stdout=subprocess.PIPE,text=True,check=True,timeout=60).stdout
    assert "ERROR" not in out and "readyok" in out,out[:900]
    lines=out.splitlines()
    values=[int(x[5:]) for x in lines if x.startswith("eval ")]
    reports=[json.loads(x[17:]) for x in lines if x.startswith("info string jepa ")]
    moves=[x.split()[1] for x in lines if x.startswith("bestmove ")]
    assert len(values)==len(reports)==len(moves)==len(boards)
    for b,row,move in zip(boards,reports,moves,strict=True):
        assert row["mode"]==mode and row["predictions"]==0
        assert b.parse_uci(move) in b.legal_moves
    return values,reports,moves


def check(engine,model):
    import chess
    model=str(model)
    assert (HERE/model).stat().st_size==604452
    boards=[chess.Board(),chess.Board("4k3/8/2p5/3P4/1N6/8/2K5/8 b - - 0 1")]
    for line in (HERE.parent/"bench/target400.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):continue
        b=chess.Board()
        for move in line.split("|",1)[1].split(): b.push_san(move)
        boards.extend([b,b.mirror()])
        if len(boards)>=64:break
    tuned,original,_=run(ORIGINAL,model,"tuned",boards)
    raw,_,_=run(ORIGINAL,model,"plain",boards)
    neural,control,_=run(engine,model,"tuned",boards)
    assert neural==raw
    for b,x,y,before,after in zip(boards,tuned,neural,original,control,strict=True):
        sign=1 if b.turn else -1
        cp,rules,total=before["blendCp"]
        assert x==sign*total and total==int((cp+rules)/2)
        assert y==sign*cp and after["blendCp"]==[cp,rules,cp]
        assert before["current"]==after["current"]
    # The inserted guard is specific to tuned. In plain, the complete reports
    # and selected moves must still agree with the unchanged 384 executable.
    assert run(engine,model,"plain",boards)==run(ORIGINAL,model,"plain",boards)
    print("Verified",len(boards),"boards with zero predictions. Static scores changed on",
          sum(a!=b for a,b in zip(tuned,neural)),"boards.",flush=True)


if __name__=="__main__":
    if not __debug__: raise RuntimeError("Verification requires Python assertions")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="Only verify an existing build")
    parser.add_argument("--model",default=DEFAULT,help="Absolute path or path relative to engine/")
    args=parser.parse_args()
    if args.check:
        check(EXE,args.model)
    else:
        with tempfile.TemporaryDirectory(prefix="jepafish-norules384-") as directory:
            binary=build(Path(directory))
            check(binary,args.model)
            shutil.copyfile(binary,EXE)
        print(EXE,EXE.stat().st_size)
