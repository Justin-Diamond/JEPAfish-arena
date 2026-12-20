"""Package the incremental single-head study with offline results and native research builds."""
from hashlib import sha256
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from single_report import ROOT, OUT, IDS, main as verify

FILES={
    "":"LICENSE package.json package-lock.json",
    "public":"jepafish.png",
    "engine":"""main.cpp build.ps1 nnue.hpp search.hpp project.hpp vendor/chess.hpp vendor/LICENSE
         test_single.py test_drift.py test_712.py test_engine.py test_policy.py test_first.py test_scale.py
         jepa-520.exe jepa-712.exe jepa-single.exe jepa-drift.exe""",
    "training":"""classic48.py scale_ablation.py single.py single_drift.py scale.py scale_named.py named520.py named10.py named10_check.py extra_labels.py train.py
        horizons.py refine.py structure.py prepare.py prepare_fast.py prepare_fast.cpp""",
    "models/named":"""named520.json named520.nnue named520.predictor named10.json named10.nnue named10.predictor named712.json named712.nnue named712.predictor""",
    "models/classic48":"JEPAfish-v1.exe JEPAfish-v1.nnue JEPAfish-v1.nnue.pred classic48.json",
    "models/single":"training.json named712.nnue named712.nnue.pred three712.nnue three712.nnue.pred",
    "models/scale":"small-jepa.json small-jepa.nnue small-baseline.nnue small-baseline.json medium-free.json",
    "bench":"""single_package.py single_report.py single_viewer.py single_matches.py named_matches.py named_controls.py single_quality.py
        single_oracle.py single_extended.py single_dependence.py ten_inspect.py concept_signal.py concept_reliance.py horizon_viewer.py scale_viewer.py first_explorer.py
        horizon_quality.py acpl.py speed.py run.py audit.py target400.txt openbench_local.py move_quality.json""",
    "runs/named":"named10-check.json",
    "runs/single":"Ten.html reliance.json signal.json dependence.json Study.md Architecture.md Matches.html games.pgn results.csv drift.json quality.json extended.json oracle.json",
    "runs/horizon":"matched-quality.json games.pgn",
}
ARCHIVE=ROOT/"release/JEPAfish-520-712.zip"


def package():
    verify()
    files=[ROOT/p/name for p,part in FILES.items() for name in part.split()]
    for n in IDS: files.extend((ROOT/f"runs/match-{n}.json",OUT/f"audit-{n}.txt"))
    with tempfile.TemporaryDirectory(dir=ARCHIVE.parent) as tmp:
        stage=Path(tmp)/ARCHIVE.name
        hashes={}
        with ZipFile(stage,"w",compression=ZIP_DEFLATED,compresslevel=4) as z:
            for p in files:
                name=p.relative_to(ROOT).as_posix()
                b=p.read_bytes()
                assert name not in hashes and p.resolve().is_relative_to(ROOT)
                assert not re.search(rb"C:[/\\]Users[/\\]|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9]{20,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY",b),name
                hashes[name]=sha256(b).hexdigest()
                z.writestr(name,b)
            intro="""# JEPAfish · Single predictor and named 520

Open [the game viewer](runs/single/Matches.html) offline or read [the study](runs/single/Study.md). Read [the proposed architecture](runs/single/Architecture.md) for the next design. Open the [position inspector](runs/single/Ten.html) for the ten formulas and piece contributions. The viewer includes current and predicted concepts where recorded. These research binaries target Windows x64 with AVX2 and FMA. Extract the archive before use.

Set the UCI Model option to the full path of the matching .nnue file. Keep each predictor file next to its .nnue file. Set Mode as follows.

| Engine | Model | Mode |
|---|---|---|
| engine/jepa-520.exe | models/named/named520.nnue | tuned |
| engine/jepa-520.exe | models/named/named10.nnue | tuned |
| engine/jepa-712.exe | models/named/named712.nnue | tuned |
| engine/jepa-single.exe | models/single/named712.nnue | foresight or fixedsix |
| engine/jepa-single.exe | models/single/three712.nnue | foresight |
| engine/jepa-drift.exe | models/single/named712.nnue | drift |

Training uses the original Lichess shards. Re-running the experiments also needs the local OpenBench service, a separate Stockfish 19 installation and the earlier raw game frames. The JSON, PGNs and offline viewer can be inspected without those dependencies. These experiments do not change the public release.
"""
            z.writestr("README.md",intro)
            hashes["README.md"]=sha256(intro.encode()).hexdigest()
            z.writestr("SHA256SUMS.txt","".join(f"{v}  {k}\n" for k,v in hashes.items()))
        folder=Path(tmp)/"check"
        with ZipFile(stage) as z:
            assert z.testzip() is None
            z.extractall(folder)
        for name,value in hashes.items():
            assert sha256((folder/name).read_bytes()).hexdigest()==value
        for test in ("test_single","test_drift"):
            subprocess.run([sys.executable,"-B",f"engine/{test}.py"],cwd=folder,check=True,timeout=90,
                           env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1"))
        stage.replace(ARCHIVE)
        print("Checked",len(hashes),"files",ARCHIVE.name,ARCHIVE.stat().st_size,"bytes",flush=True)


if __name__=="__main__":
    package()
