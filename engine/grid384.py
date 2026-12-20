"""Build the isolated tuned grid evaluator and verify it against dense NumPy.

Run with --verify-only --net models/grid384/named.jpc models/grid384/blind.jpc
to verify both real checkpoints without rebuilding.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

os.environ["OPENBLAS_NUM_THREADS"]="1"
from test_drift import boards
from test_engine import HERE, chess, np
from test_boosted import positional

EXE=HERE/"jepa-grid384.exe"
TUNED=HERE/"jepa-384.exe"
MAGIC=b"JPG38401"
SHAPES=[(13,12,3,3),(13,),(32,13,3,3),(32,),(23,32),(23,),
        (384,368),(384,),(9,384),(9,)]
SIZE=8+4*sum(int(np.prod(s)) for s in SHAPES)
assert SIZE==604460


def generate(folder):
    for name in ("search.hpp","nnue.hpp","vendor/chess.hpp","project.hpp"):
        (folder/name).parent.mkdir(exist_ok=True)
        shutil.copyfile(HERE/name,folder/name)
    shutil.copyfile(HERE/"grid384.hpp",folder/"wide.hpp")
    main=(HERE/"main.cpp").read_text(encoding="utf8")
    for src,dst in [
        ("JEPAfish Wide CNN","JEPAfish Grid 384"),
        ('dir/"jepa.jpc"','dir/"grid384.jpc"'),
        ('"conv-wide"/"jepa.jpc"','"grid384"/"named.jpc"'),
        ("engine.resize(16);","engine.resize(16);\n    engine.blended=true;"),
        ("type combo default conv var conv","type combo default blended var conv"),
    ]:
        assert main.count(src)==1,src
        main=main.replace(src,dst)
    (folder/"main.cpp").write_text(main,encoding="utf8")
    # No search source changes. Both builds use tuned pruning, reductions,
    # time management and root search without live forecasting.
    compiler=HERE/".compiler/ziglang/zig.exe"
    subprocess.run([compiler,"c++","-std=c++17","-O3","-DNDEBUG","-march=haswell",
                    "-ffp-contract=fast","-fno-math-errno","-fno-trapping-math",
                    "-DJEPA_CONV","-DJEPA_WIDE","-s","main.cpp","-o",EXE.name],
                   cwd=folder,check=True)
    return folder/EXE.name

def reference(positions,path):
    buf=path.read_bytes()
    assert len(buf)==SIZE and buf[:8]==MAGIC
    values=np.frombuffer(buf,dtype="<f4",offset=8).astype(np.float64)
    assert np.isfinite(values).all()
    arrays=[]
    for shape in SHAPES:
        n=np.prod(shape)
        arrays.append(values[:n].reshape(shape))
        values=values[n:]
    assert not values.size
    a,ba,b,bb,c,bc,d,bd,h,bh=arrays
    x=np.zeros((len(positions),12,8,8))
    for i,board in enumerate(positions):
        for sq,p in board.piece_map().items():
            channel=p.piece_type-1+6*(board.turn!=p.color)
            y,f=divmod(sq if board.turn else sq^56,8)
            x[i,channel,y,f]=1

    def conv(z,w,bias,stride):
        pad=np.pad(z,((0,0),(0,0),(1,1),(1,1)))
        windows=np.lib.stride_tricks.sliding_window_view(pad,(3,3),axis=(2,3))
        raw=np.einsum("ncyxij,ocij->noyx",windows[:,:,::stride,::stride],w,optimize=True)
        return np.maximum(raw+bias[None,:,None,None],0.)

    x=conv(x,a,ba,1)
    x=conv(x,b,bb,2)
    x=np.maximum(np.einsum("ncyx,oc->noyx",x,c,optimize=True)+bc[None,:,None,None],0.)
    z=np.clip(x.reshape(-1,368)@d.T+bd,0,1)
    return z@h.T+bh


def uci(exe,commands):
    return subprocess.run([exe],cwd=HERE,input="\n".join(["uci",*commands,"quit",""]),
        capture_output=True,text=True,check=True,timeout=90).stdout


def run(exe,path,positions,mode,budget):
    field="Model" if mode=="tuned" else "EvalFile"
    commands=[f"setoption name {field} value {os.path.relpath(path,HERE)}",
              f"setoption name Mode value {mode}","setoption name Hash value 16"]
    for board in positions:
        commands+=["ucinewgame","position fen "+board.fen(),"eval",f"go nodes {budget}","isready"]
    output=uci(exe,commands)
    assert "ERROR" not in output and output.count("readyok")==len(positions),output[:900]
    if mode!="tuned":
        assert "option name Mode type combo default blended var conv var blended" in output
        assert "option name EvalFile type string" in output
    reports=[json.loads(line[17:]) for line in output.splitlines() if line.startswith("info string jepa ")]
    scores=[int(line[5:]) for line in output.splitlines() if line.startswith("eval ")]
    moves=[line.split()[1] for line in output.splitlines() if line.startswith("bestmove ")]
    for board,row,move in zip(positions,reports,moves,strict=True):
        assert row["mode"]==mode and row["predictions"]==0
        assert board.parse_uci(move) in board.legal_moves
    traces=[re.sub(r" nps \d+ time \d+","",s) for s in output.splitlines()
            if s.startswith(("info depth ","bestmove "))]
    return np.asarray(scores),reports,traces


def verify(exe,path,positions):
    metadata=path.with_suffix(".json")
    if metadata.exists():
        info=json.loads(metadata.read_bytes())
        assert info["sha256"]==sha256(path.read_bytes()).hexdigest()
        assert info["trainable_evaluator_parameters"]==148033
        assert info["bytes"]==SIZE and info["mode"]=="blended"
        # Named exports select the last eight activations. A blind export
        # retains only zero padding where those display rows would be.
        raw=np.frombuffer(path.read_bytes(),dtype="<f4",offset=8)
        selectors=raw[-9-8*384:-9].reshape(8,384)
        expected=np.zeros_like(selectors)
        if info["concept_supervision"]:
            expected[:,-8:]=np.eye(8)
        np.testing.assert_array_equal(selectors,expected)
        assert not raw[-8:].any()
    expected=reference(positions,path)
    rules=[positional(b)*(1 if b.turn else -1) for b in positions]
    neural,raw,_=run(exe,path,positions,"conv",128)
    blended,mixed,_=run(exe,path,positions,"blended",256)
    np.testing.assert_allclose(neural,(100*expected[:,0]).clip(-20000,20000),atol=.506,rtol=0)
    np.testing.assert_array_equal(blended,np.trunc((neural+rules)/2))
    for i,board in enumerate(positions):
        sign=1 if board.turn else -1
        concepts=expected[i,1:].reshape(4,2)[:,::sign]*np.array([40,100,100,100])[:,None]
        for row,score in [(raw[i],neural[i]),(mixed[i],blended[i])]:
            assert (row["neuralCp"],row["rulesCp"],row["evalCp"])==(neural[i],rules[i],score)
            assert row["blendCp"]==[sign*neural[i],sign*rules[i],sign*score]
            np.testing.assert_allclose(row["current"],concepts,atol=.012,rtol=0)
    print("Verified",path.name,len(positions),"boards, neural and blended scores, eight reporting rows and legal moves.",flush=True)


def fixtures(exe,tmp,positions):
    sample=tmp/"synthetic grid.jpc"
    rng=np.random.default_rng(384)
    arrays=[rng.normal(0,.145,s).astype("<f4") for s in SHAPES]
    arrays[7]+=.37
    sample.write_bytes(MAGIC+b"".join(a.tobytes() for a in arrays))
    verify(exe,sample,positions)
    # Force the neural component to be the same in both engines. Nonzero
    # piece-square values still vary across boards, captures and promotions.
    for a in arrays:
        a.fill(0)
    arrays[-1][0]=.37
    sample.write_bytes(MAGIC+b"".join(a.tobytes() for a in arrays))
    sparse=tmp/"constant.nnue"
    np.concatenate([np.zeros(151104,dtype="<f4"),arrays[-1]]).tofile(sparse)
    scores,_,traces=run(exe,sample,positions,"blended",1600)
    ref,_,other=run(TUNED,sparse,positions,"tuned",1600)
    np.testing.assert_array_equal(scores,ref)
    assert traces==other
    print("Verified",len(positions),"tuned 384 search traces with identical static values.",flush=True)
    good=sample.read_bytes()
    for corrupt in (b"JPWIDE01"+good[8:],good[:-1],good+b"x"):
        sample.write_bytes(corrupt)
        assert "ERROR" in uci(exe,[f"setoption name EvalFile value {sample}"])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Validation requires assertions")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only",action="store_true")
    parser.add_argument("--net",type=Path,nargs="+",default=[])
    opts=parser.parse_args()
    positions=boards()[:64]
    assert len(positions)==64 and {b.turn for b in positions}=={True,False}
    with tempfile.TemporaryDirectory(prefix="grid384-") as folder:
        tmp=Path(folder)
        exe=EXE if opts.verify_only else generate(tmp)
        fixtures(exe,tmp,positions)
        for path in opts.net:
            verify(exe,path.resolve(strict=True),positions)
        if not opts.verify_only:
            shutil.copyfile(exe,EXE)
    print(EXE,EXE.stat().st_size,"bytes")
