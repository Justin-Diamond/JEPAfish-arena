"""Build and verify the 1,040-activation tuned UCI player without editing shared sources."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
from test_drift import boards
from test_engine import HERE, embed, np, readout, score, unpack
from test_policy import run
from test_scale import save

EXE = HERE/"jepa-1040.exe"
REF = HERE.parent/"models/named/dozen384.nnue"
WIDTH = 520


def shapes(width):
    return [(768,width),(width,),(9,2*width),(9,)]


def generate(folder):
    for file in ("search.hpp","project.hpp","vendor/chess.hpp"):
        (folder/file).parent.mkdir(exist_ok=True)
        shutil.copyfile(HERE/file,folder/file)
    # Use the same tuned engine and wire format. Only change the accumulator
    # width and UCI identification in private copies.
    header = (HERE/"nnue.hpp").read_text(encoding="utf8")
    selector = "#elif defined(JEPA_WIDTH384)\nconstexpr int N = 192;"
    assert header.count(selector)==1
    header = header.replace(selector,"#elif defined(JEPA_WIDTH1040)\nconstexpr int N = 520;")
    (folder/"nnue.hpp").write_text(header,encoding="utf8")
    main = (HERE/"main.cpp").read_text(encoding="utf8")
    assert main.count("JEPAfish 384 NNUE")==1
    main = main.replace("JEPA_WIDTH384","JEPA_WIDTH1040").replace("JEPAfish 384 NNUE","JEPAfish 1040 NNUE")
    (folder/"main.cpp").write_text(main,encoding="utf8")
    compiler = HERE/".compiler/ziglang/zig.exe"
    subprocess.run([compiler,"c++","-std=c++17","-O3","-DNDEBUG","-march=haswell",
                    "-ffp-contract=fast","-fno-math-errno","-fno-trapping-math","-DJEPA_WIDTH1040",
                    "-s","main.cpp","-o",EXE.name],cwd=folder,check=True)
    return folder/EXE.name


def verify(net,exe):
    weights = unpack(net,shapes(WIDTH))
    cases = boards()
    trace = []
    for board,move,info,lines in run(net,"tuned",cases,"go nodes 1600",exe):
        assert move in board.legal_moves and info["mode"]=="tuned"
        assert info["predictions"]==0 and "forecast" not in info
        z = embed(board,weights,board.turn)
        cp = (100 if board.turn else -100)*score(z,weights)[0]
        assert abs(info["blendCp"][0]-cp)<=.502
        np.testing.assert_allclose(info["current"],readout(z,weights,board.turn),atol=.051)
        trace.append((move,info,lines))
    assert len(trace)==len(cases)
    print("Verified native score and concept parity",net.name,len(trace),"positions",flush=True)
    return trace


def parity(folder,exe):
    # Prepend 328 zeros to each view. SIMD lane assignments and the twelve
    # trailing named slots are preserved, so every search trace must match.
    gap = WIDTH-192
    f,b,h,o = unpack(REF,shapes(192))
    tmp = folder/"large.nnue"
    save(tmp,[np.pad(f,((0,0),(gap,0))),np.pad(b,(gap,0)),
              np.pad(h.reshape(9,2,192),((0,0),(0,0),(gap,0))),o])
    assert tmp.stat().st_size==4*409249
    expected = [(m,r,t) for _,m,r,t in run(REF,"tuned",boards(),"go nodes 1600",HERE/"jepa-384.exe")]
    assert verify(tmp,exe)==expected
    print("Padded 384 and 1040 agree on complete search traces.",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only",action="store_true")
    parser.add_argument("--net",type=Path,help="Also verify an actual 1040 export.")
    args=parser.parse_args()
    if not __debug__:
        raise RuntimeError("Verification requires assertions.")
    with tempfile.TemporaryDirectory(prefix="jepafish-1040-") as tmp:
        exe=EXE if args.verify_only else generate(Path(tmp))
        parity(Path(tmp),exe)
        if args.net:
            verify(args.net.resolve(strict=True),exe)
        if not args.verify_only:
            shutil.copyfile(exe,EXE)
    print(EXE,EXE.stat().st_size,"bytes")
