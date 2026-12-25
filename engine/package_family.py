"""Standalone Windows x64 UCI builds for the full-bounds evaluator pair."""
import os, subprocess, sys, hashlib, zipfile, shutil
from pathlib import Path
from unittest.mock import patch
import package_flagship as source

ROOT=Path(__file__).resolve().parents[1]

def build(name,model):
    folder=ROOT/'runs'/'family'/name
    folder.mkdir(parents=True,exist_ok=True)
    with patch.object(subprocess,'run'):
        source.compile_release(folder)
    main=folder/'main.cpp'
    text=main.read_text().replace('engine.mode=SUPER;', 'engine.mode=TUNED;').replace('id name JEPAfish', 'id name '+name)
    text=text.replace('evalData[], predictionData[]','evalData[]')
    text='\n'.join(l for l in text.splitlines() if not ('pred=make_unique' in l or 'std::memcpy(pred.get' in l or 'predictionData' in l))
    text=text.replace(r'live.nnue\"\n"',r'live.nnue\"\n.text\n");')
    weights=(ROOT/'public'/'engine'/model).read_bytes()
    assert len(weights)==604452 and 'engine.mode=TUNED' in text
    main.write_text(text+'\n// '+hashlib.sha256(weights).hexdigest()+'\n')
    (folder/'live.nnue').write_bytes(weights)
    (folder/'live.nnue.pred').unlink(missing_ok=True)
    exe=folder/(name+'.exe')
    subprocess.run([os.environ.get('ZIG','zig'),'c++','-target','x86_64-windows-gnu',*source.FLAGS[1:-1],exe],cwd=folder,check=True)
    assert weights in exe.read_bytes()
    print(name,exe.stat().st_size,hashlib.sha256(exe.read_bytes()).hexdigest())
    target=ROOT/'public'/(name+'-Windows-x64.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        z.write(exe,exe.name)
        z.write(ROOT/'LICENSE','LICENSE')
        z.write(ROOT/'engine/vendor/LICENSE','chess-library-LICENSE')
        z.writestr('README.txt',name+' for Windows x64\n\nExtract the executable and add it to a UCI chess interface. Requires AVX2, FMA and BMI2. Weights are embedded.\n148,033 parameters, 12 labeled units per side, full search bounds. No predictor runs during play.\nhttps://jepafish.com/\n')
    target.with_suffix('.sha256').write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name+'\n')

if __name__=='__main__':
    build('JEPAfish','JEPAfish-384.nnue')
    build('NNUE-Benchmark','Benchmark-384.nnue')
