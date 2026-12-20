"""Build a temporary 384 search variant. Original engine sources stay untouched."""
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
EXE = HERE/"jepa-protect384.exe"


def change(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"Expected one source match for {old!r}")
    return src.replace(old,new)


def build(tmp):
    # Copy only the headers required by the existing -Presearch384 build.
    for file in ("nnue.hpp","project.hpp","vendor/chess.hpp"):
        (tmp/file).parent.mkdir(exist_ok=True)
        shutil.copyfile(HERE/file,tmp/file)
    main = (HERE/"main.cpp").read_text(encoding="utf8")
    main = change(main,"JEPAfish Presearch 384","JEPAfish Protect 384")
    main = change(main,'v!="ordering"&&v!="order6"&&v!="foresight"',
                  'v!="protect"&&v!="current"')
    main = change(main,"expected tuned, ordering, order6 or foresight","expected tuned, protect or current")
    main = change(main,"var tuned var ordering var order6 var foresight","var tuned var current var protect")
    (tmp/"main.cpp").write_text(main,encoding="utf8")
    s = (HERE/"search.hpp").read_text(encoding="utf8")
    s = change(s,"           FIXED_SIX\n","           FIXED_SIX, PROTECT, CURRENT\n")
    s = change(s,',"order6"',',"order6","protect","current"')
    s = change(s,"    int bestQuiet;", """    int bestQuiet, ranked, protections, firstDepth;
    Move nominee{0};""")
    s = change(s,"return mode==ORDERING || mode==FIXED_SIX;","return false;")
    s = change(s,"return orderForecast() || rootAdjustment();","return mode==PROTECT || mode==CURRENT;")
    s = change(s,"return predictive() || atFrontier();","return mode==PROTECT;")
    s = change(s,"        nodes=probes=hits=predictions=selective=0;", """        nodes=probes=hits=predictions=selective=0;
        ranked=protections=firstDepth=bestQuiet=0;
        nominee=Move(0);""")
    begin = s.index("    void predict(const Movelist& root)")
    end = s.index("\n#endif\n    int search(",begin)
    s = s[:begin]+"""    void predict(const Movelist& root) {
        // Select one move once per position. Keep the first tied maximum in
        // legal generation order. No fallback if this move is never reduced.
        for (auto m:root) {
            if (board.isCapture(m) || m.typeOf()==Move::PROMOTION) continue;
            acc[1].update(acc[0],board,m);
            const auto x=acc[1].embed(1-int(board.sideToMove()));
            const int cp=-value(mode==PROTECT ? forecast(x,horizon) : x);
            if (!ranked || cp>bestQuiet) { bestQuiet=cp; nominee=m; }
            ++ranked;
            predictions+=mode==PROTECT;
        }
    }"""+s[end:]
    # This is the only change inside alpha-beta. Nomination has no effect
    # unless ordinary search is about to reduce this same root move.
    s = change(s,"            if(!ply&&reducible) {","""            if(!ply&&reducible) {
                if (ranked && m==nominee && r>0) {
                    --r;
                    if (!protections++) firstDepth=depth;
                }""")
    # Keep current/off free of any post-search forecasts as well. The only
    # predictor calls counted are for actual candidate ranking.
    begin = s.index("        if(pred) out<<",s.index("#elif defined(JEPA_DRIFT)",s.index("    void report(")))
    end = s.index("\n#endif",begin)
    s = s[:begin]+r'''        out<<",\"ranked\":"<<ranked<<",\"protections\":"<<protections
           <<",\"firstDepth\":"<<firstDepth;
        if (mode==PROTECT) out<<",\"horizon\":"<<horizon;
        if (ranked) out<<",\"nominee\":\""<<uci::moveToUci(nominee)<<"\",\"rankCp\":"<<bestQuiet;'''+s[end:]
    (tmp/"search.hpp").write_text(s,encoding="utf8")
    compiler = HERE/".compiler/ziglang/zig.exe"
    subprocess.run([compiler,"c++","-std=c++17","-O3","-DNDEBUG","-march=haswell",
                    "-ffp-contract=fast","-fno-math-errno","-fno-trapping-math","-DJEPA_WIDTH384",
                    "-DJEPA_SINGLE","-DJEPA_PRESEARCH","-s","main.cpp","-o",EXE.name],
                   cwd=tmp,check=True)
    shutil.copyfile(tmp/EXE.name,EXE)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="jepafish-protect384-") as d:
        build(Path(d))
    print(EXE, EXE.stat().st_size)
