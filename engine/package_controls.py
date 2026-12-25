"""Build either supervised Windows control with the flagship search.

Run from the Arena root with Zig on PATH. Pass a weights directory containing
eval.nnue and eval.curve for the 197,633-parameter control, or pass the path
to the original 148,033-parameter benchmark.nnue file. Build in a separate
output directory to preserve the released JEPAfish.
"""
from pathlib import Path
import os,shutil,subprocess,sys
from unittest.mock import patch
import package_flagship as p

def build(model,dest):
    dest.mkdir(exist_ok=True,parents=True)
    folder=dest
    with patch.object(subprocess,'run'):
     p.compile_release(folder)
    main=folder/'main.cpp'
    s=main.read_text().replace('engine.mode=SUPER;','engine.mode=FIXED;').replace('id name JEPAfish','id name Fixed NNUE')
    s=s.replace('evalData[], predictionData[]','evalData[]')
    s='\n'.join(l for l in s.splitlines() if not ('pred=make_unique' in l or 'std::memcpy(pred.get' in l or 'predictionData' in l))
    s=s.replace('live.nnue\\"\\n"','live.nnue\\"\\n.text\\n");')
    main.write_text(s)
    assert 'predictionData' not in s and 'engine.mode=FIXED' in s
    exact=model.is_dir()
    if exact:
        weights=extend(model,dest)
        main.write_text(main.read_text().replace('Fixed NNUE','Equal NNUE'))
    else:
        weights=model.read_bytes()
        assert len(weights)==151113*4
        (dest/'live.nnue').write_bytes(weights)
    import hashlib
    # Include the embedded binary digest in compiled source for Zig cache invalidation.
    main.write_text(main.read_text()+"\n// weights "+hashlib.sha256(weights).hexdigest()+"\n")
    exe=dest/('Equal.exe' if exact else 'Fixed.exe')
    subprocess.run([os.getenv('ZIG','zig'),'c++','-target','x86_64-windows-gnu',*p.FLAGS[1:-1],exe],cwd=dest,check=True)
    assert weights in exe.read_bytes()
    print('Verified',exe,exe.stat().st_size)

def extend(model,dest):
    weights=(model/'eval.nnue').read_bytes()+(model/'eval.curve').read_bytes()
    assert len(weights)==(201481+256)*4
    (dest/'live.nnue').write_bytes(weights)
    src=dest/'nnue.hpp'
    s=src.read_text().replace('constexpr int N = 192;', 'constexpr int N = 256;').replace('N==260 || N==192','N==260 || N==192 || N==256')
    s=s.replace('using Vector = array<float,2*N>;', 'using Vector = array<float,2*N>;\ninline Half pairCurve{};')
    old='sum=_mm256_fmadd_ps(_mm256_loadu_ps(&net->head[0][v*N+j]),x,sum);'
    assert s.count(old)==1
    s=s.replace(old,'''auto c=_mm256_loadu_ps(&pairCurve[j]);
                    auto w=_mm256_loadu_ps(&net->head[0][v*N+j]);
                    auto slope=v ? _mm256_fnmadd_ps(c,x,w) : _mm256_fmadd_ps(c,x,w);
                    sum=_mm256_fmadd_ps(slope,x,sum);''')
    s=s.replace("return dot(net->head[k],x)+net->output[k];", """float total=dot(net->head[k],x)+net->output[k];
        if(k==0)for(int j=0;j<N;++j) total+=pairCurve[j]*(x[j]*x[j]-x[j+N]*x[j+N]);
        return total;""")
    src.write_text(s)
    main=dest/'main.cpp'
    s=main.read_text().replace('sizeof(Network)==604452 && sizeof(Predictor)==198400','sizeof(Network)==805924 && sizeof(pairCurve)==1024').replace('    engine.mode=FIXED;', '    std::memcpy(pairCurve.data(),evalData+sizeof(Network),sizeof(pairCurve));\n    engine.mode=FIXED;')
    main.write_text(s)
    return weights

if __name__=='__main__':
    build(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
