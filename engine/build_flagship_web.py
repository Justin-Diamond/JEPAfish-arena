"""Build the live four-ply and fixed-window Arena players from the native source generator."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess
from super384 import HERE, ROOT, NET, PRED, build, weights, change

WEB = ROOT / "public/engine"

def main():
    weights()
    assert NET.read_bytes() == (WEB/"JEPAfish-384.nnue").read_bytes()
    assert (ROOT/"models/benchmark384-million/benchmark.nnue").read_bytes() == (WEB/"Benchmark-384.nnue").read_bytes()
    with TemporaryDirectory(prefix="jepafish-web-") as tmp:
        cwd = Path(tmp)
        # Reuse the exact search implementation that generates the UCI build.
        build(cwd)
        src = (HERE/"web.cpp").read_text(encoding="utf8")
        src = change(src, "    engine.mode=TUNED;\n    net=", "    engine.mode=baseline ? FIXED : SUPER;\n    net=")
        src = change(src, "    pred.reset();\n#else", """    static_assert(sizeof(Predictor)==198400);
    pred.reset();
    if(!baseline) pred=make_unique<Predictor[]>(1);
#else""")
        src = change(src, "#ifndef JEPA_WIDTH384\nextern \"C\" Predictor* predictors() { return pred.get(); }\n#endif",
                     'extern "C" Predictor* predictors() { return pred.get(); }')
        (cwd/"web.cpp").write_text(src,encoding="utf8")
        wasm = "JEPAfish-live.wasm"
        subprocess.run([HERE/".compiler/ziglang/zig.exe","c++","-target","wasm32-wasi",
            "-mexec-model=reactor","-std=c++17","-O3","-DNDEBUG","-fno-exceptions","-DCHESS_NO_EXCEPTIONS",
            "-DJEPA_WIDTH384","-msimd128","-s",*["-Wl,--export="+fn for fn in ("setup","inputBuffer","think","predictors")],
            "web.cpp","-o",wasm],cwd=cwd,check=True)
        shutil.copyfile(cwd/wasm,WEB/wasm)
        shutil.copyfile(PRED,WEB/"JEPAfish-live.pred")

if __name__=="__main__":
    main()
