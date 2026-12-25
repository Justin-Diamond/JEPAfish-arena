"""Build with Zig 0.14.1, using the released width-12 UCI search and WASI bridge."""
from pathlib import Path
import subprocess,os,tempfile
from build import HERE,ROOT
web=(HERE.parent/'web.cpp').read_text()
src='#define JEPA_MINNOW\n' + web[:web.index('#include "search.hpp"')] + r'''
#include "search.hpp"
using namespace jepa;
static Engine engine;
static char positionText[16384];
extern "C" Network* setup(int) {
    static_assert(N==12 && sizeof(Network)==37812);
    engine.mode=PLAIN;
    net=make_unique<Network>();
    return net.get();
}
extern "C" char* inputBuffer() {return positionText;}
static void staticReport(bool terminal) {
    engine.acc[0].reset(engine.board);
    cout<<"{\"mode\":\"minnow\",\"evalCp\":"<<engine.evaluate(0)
        <<",\"terminal\":"<<(terminal?"true":"false")<<"}"<<endl;
}
''' + web[web.index('static void pieceReport()'):].replace('JEPA_WIDTH384','JEPA_MINNOW')
with tempfile.TemporaryDirectory() as temp:
    cpp=Path(temp)/'web.cpp'
    cpp.write_text(src)
    subprocess.run([os.environ.get('ZIG','zig'),'c++','-target','wasm32-wasi','-mexec-model=reactor',
        '-std=c++17','-O3','-DNDEBUG','-fno-exceptions','-DCHESS_NO_EXCEPTIONS','-msimd128','-s',
        *['-Wl,--export='+fn for fn in ('setup','inputBuffer','think')],
        '-I',str(HERE),str(cpp),'-o',str(ROOT/'public/minnow/JEPAminnow.wasm')],check=True)
