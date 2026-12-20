"""Create a checked, deterministic JEPAfish research archive for OpenBench 471–496."""
from collections import Counter
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/"release/JEPAfish-dozen.zip"
IDS=range(471,497)
NAMED=("named520","named712","named10","structure-p","structure-n","structure-q","structure-nq",
       "structure712","predictive712","dozen","dozen384","dozen712")
FORECAST={"presearch":"structure-nq","presearch12":"dozen","presearch384":"dozen384"}
FILES={
    "":"""LICENSE package.json package-lock.json index.html main.jsx vite.config.js active384.js SearchForecast.jsx
        ConceptComparison.jsx concept-comparison.css dozen.js dozen.test.js
        PositionEval.jsx position-eval.css PositionInsight.jsx position-insight.css
        Leaderboard.jsx leaderboard.css Lookahead.jsx Play.jsx play.css play-game.js
        games.js insight.js official.js badges.js championship.json style.css
        projection-server.js projection-server.test.js play-game.test.js badges.test.js dashboard.test.js
        build-official.js preview.js""",
    "public":"jepafish.png",
    "public/engine":"chess-library-LICENSE.txt JEPAfish-384.nnue Benchmark-384.nnue JEPAfish-384.wasm worker.js",
    "public/opponents":"worker.js",
    "public/logos":"""README.md arasan.gif benchmark-nnue.svg chessgpt.svg chessjepa.png koivisto.png
        lc0.svg lewm.svg reckless.png rubichess.png stockfish.png tinypawn-david.svg tinypawn-goliath.svg""",
    "engine":"""main.cpp build.ps1 nnue.hpp search.hpp wide.hpp project.hpp vendor/chess.hpp vendor/LICENSE
        protect384.py jepa-protect384.exe web.cpp build-web384.ps1 test_web384.py test_web.py test_flex6_release.py
        PRESEARCH.md test_order384.py jepa-order384.exe jepa-384.exe jepa-520.exe jepa-712.exe jepa-presearch.exe jepa-grid712.exe
        test_presearch.py test_single.py test_drift.py test_scale.py test_engine.py test_policy.py test_first.py
        test_wide.py test_boosted.py test_conv.py test_712.py""",
    "training":"""train.py scale.py scale_named.py named520.py named10.py extra_labels.py
        benchmark384_pilot.py benchmark384.py dozen_unlabeled.py
        nq_targets.py structure_sweep.py structure712.py presearch.py single.py
        dozen_million.py million.py million_data.py dozen.py dozen_width.py dozen_cnn.py wide.py conv_pilot.py horizons.py refine.py
        structure.py prepare.py prepare_fast.py prepare_fast.cpp""",
    "models/named":"benchmark384.json benchmark384.nnue",
    "models/scale":"small-jepa.json medium-free.json",
    "bench":"""dozen_package.py dozen_report.py live384_quality.py live384_matches.py live384_view.py selection.py presearch_view.py dozen_matches.py dozen_grid.py dozen_exact.py
        dozen_quality.py protect384_quality.py future_risk.py presearch_matches.py presearch_quality.py
        structure_matches.py named_matches.py board_probe.py nq_inspect.py ten_inspect.py nq_screen.py
        single_report.py single_viewer.py horizon_viewer.py scale_viewer.py first_explorer.py
        single_extended.py single_oracle.py single_quality.py horizon_quality.py acpl.py speed.py
        run.py audit.py openbench_local.py move_quality.json field.json target400.txt""",
    # Only prior opening metadata and the cached position judgments are needed.
    "runs":"match-470.json",
    "runs/single":"""Selection.md Live384.html live384.csv live384.pgn live384_quality.json protect384_quality.json dozen384_exact.json Trials.html trials.csv trials.pgn Dozen.html dozen.csv dozen.pgn
        Pieces.html board_probe.json nq_screen.json presearch_quality.json dozen_quality.json
        future_risk.json dozen_exact.json extended.json cnn512-verify.json cnn712-verify.json""",
}
README="""# JEPAfish · Twelve-concept evaluation and move ordering

Extract the archive before opening the [study](runs/single/Selection.md). This pilot covers 48,000 training games and 5,220 OpenBench games in 26 matches. The interactive viewers run offline.

| Study | Games | Statistics | PGN |
|---|---|---|---|
| Concepts, width and ordering · 471–482 | [Replay](runs/single/Trials.html) | [CSV](runs/single/trials.csv) | [PGN](runs/single/trials.pgn) |
| Twelve concepts and convolutional models · 483–492 | [Replay](runs/single/Dozen.html) | [CSV](runs/single/dozen.csv) | [PGN](runs/single/dozen.pgn) |
| Live search with 384 activations · 493–496 | [Replay](runs/single/Live384.html) | [CSV](runs/single/live384.csv) | [PGN](runs/single/live384.pgn) |

## JEPAfish Arena

The active dashboard compares JEPAfish 384 and Benchmark NNUE on the current board and on a board selected along the alpha–beta search line. Both evaluators estimate twelve named concepts per side. The board formulas give the corresponding rule values. The ply label counts half-moves from the displayed board. Both workers score the selected board directly. Neither active worker loads a separate live predictor.

Both pilot evaluators have 192 activations per side and share the same twelve targets. JEPAfish also learned to predict a future representation during training. The benchmark used supervised training alone. The matching exports are under public/engine. The [supervised pilot trainer](training/benchmark384_pilot.py) and [JEPA pilot trainer](training/dozen_width.py) are included.

Historical studies retain their own configurations. The [position inspector](runs/single/Pieces.html) uses the older ten-concept model with merged pawn features. The three game viewers show readings recorded by the native engines. A missing reading indicates unavailable telemetry. The separate [selective-search test](runs/single/protect384_quality.json) used 500 fixed positions and contributed no games to the match total.

## Native models

The research executables target Windows x64 with AVX2 and FMA. Supply an absolute model path through the shown UCI option. Keep each .nnue.pred file beside its .nnue evaluator. The separate .predictor files are training artifacts.

| Executable under engine/ | UCI option | File under models/ | Mode |
|---|---|---|---|
| jepa-384.exe | Model | named/dozen384.nnue or named/benchmark384.nnue | tuned |
| jepa-protect384.exe | Model | presearch384/shared384.nnue | tuned, current or protect |
| jepa-order384.exe | Model | presearch384/shared384.nnue or presearch384/three384.nnue | tuned, ordering, order6 or foresight |
| jepa-520.exe | Model | named/dozen.nnue or named/structure-nq.nnue | tuned |
| jepa-712.exe | Model | named/dozen712.nnue, named/structure712.nnue or named/predictive712.nnue | tuned |
| jepa-presearch.exe | Model | presearch12/shared520.nnue or presearch/shared520.nnue | tuned, ordering, order6 or foresight |
| jepa-presearch.exe | Model | presearch12/three520.nnue or presearch/three520.nnue | ordering |
| jepa-grid712.exe | EvalFile | dozen-cnn/cnn512.jpc or dozen-cnn/cnn712.jpc | blended |

The presearch directory contains the merged-pawn model. The presearch12 directory contains the twelve-concept model. In ordering mode, forecasts change quiet move priority at the root. In foresight mode they can adjust candidate scores. In tuned mode they have no live influence on play.

## Reproduction

The package includes training scripts, evaluation scripts, the exact native builds, experiment configurations, a matched position panel, audit records and the web component sources. SHA256SUMS.txt records every payload file. Match 470 is included solely as opening schedule metadata for the next series. The static replay pages contain all games from matches 471–496.

The three CSVs and report can be checked without a web service. Repeating training requires the original Lichess shards and the Python dependencies including PyTorch, NumPy, SciPy and python-chess. Run training in a separate working directory with clean output paths. Repeating matches or rebuilding the viewers from raw telemetry requires the local OpenBench service and its per-ply replay files. Repeating the move-quality panel requires a separate Stockfish 19 binary. The complete public site database, historical V1 and HQ reanalysis weights, and later training runs are outside this pilot.

Run `npm ci` and `node --test dozen.test.js` to check the dashboard model reader. Run `python bench/dozen_package.py --check-workers` on Windows with Node, NumPy and python-chess to compare both pilot workers against the native engine. Run `python bench/selection.py --check` to check the study.
"""

# Explicit allowlist. New model files, caches, logs and private services never enter implicitly.
def members():
    paths=[(Path(base)/name).as_posix() for base,files in FILES.items() for name in files.split()]
    for stem in NAMED:
        paths.extend(f"models/named/{stem}.{suffix}" for suffix in ("nnue","json","predictor"))
    for stem in ("cnn512","cnn712"):
        paths.extend(f"models/dozen-cnn/{stem}.{suffix}" for suffix in ("jpc","json","predictor"))
    for folder in FORECAST:
        paths.append(f"models/{folder}/training.json")
        for stem in (("shared384","three384") if folder=="presearch384" else ("shared520","three520")):
            paths.extend(f"models/{folder}/{stem}.{suffix}" for suffix in ("nnue","nnue.pred"))
    for i in IDS:
        paths.extend((f"runs/match-{i}.json",f"runs/single/audit-{i}.txt"))
    assert len(paths)==len(set(paths))
    return sorted(paths)


def verify(root,hashes):
    def read(name):
        return json.loads((root/name).read_bytes())
    for stem in (*NAMED,"cnn512","cnn712"):
        cnn=stem.startswith("cnn")
        base=("models/dozen-cnn/" if cnn else "models/named/")+stem
        m=read(base+".json")
        assert m["sha256"]==hashes[base+(".jpc" if cnn else ".nnue")],stem
        assert m["predictor_sha256"]==hashes[base+".predictor"],stem
        assert m["training_games"]==48000 and m["validation_games"]==2000
        if cnn:
            check=read(f"runs/single/{stem}-verify.json")
            assert check["sha256"]==m["sha256"] and check["engine_sha256"]==hashes["engine/jepa-grid712.exe"]
    for folder,base in FORECAST.items():
        meta=read(f"models/{folder}/training.json")
        assert meta["frozen_base"]==f"models/named/{base}.nnue" and meta["horizons"]==[4,6,8]
        for name in (("shared384","three384") if folder=="presearch384" else ("shared520","three520")):
            network=f"models/{folder}/{name}.nnue"
            assert hashes[network]==meta["files"][name]["sha256"]==hashes[meta["frozen_base"]]
            assert hashes[network+".pred"]==meta["files"][name]["pred_sha256"]
    for label,stem in (("JEPAfish","dozen384"),("Benchmark","benchmark384")):
        net=f"public/engine/{label}-384.nnue"
        meta=read(f"models/named/{stem}.json")
        assert hashes[net]==hashes[f"models/named/{stem}.nnue"]==meta["sha256"]
        assert (root/net).stat().st_size==4*meta["evaluator_parameters"]==604452
        assert (meta["training_games"],meta["validation_games"],meta["training_positions"])==(48000,2000,2583267)
        assert (meta["batch"],meta["epochs"],meta["seed"],meta["explicit_per_side"])==(4096,7,42,12)
        assert len(meta["named_terms"])==12 and meta["trainable_evaluator_parameters"]==148033
        if label=="JEPAfish":
            pilot=meta
        else:
            assert meta["mode"]=="baseline" and meta["concept_supervision"] and "predictor_sha256" not in meta
            assert meta["initial_sha256"]==pilot["initial_sha256"] and meta["control_sha256"]==pilot["sha256"]
            assert all(row["indices"]==pilot["named_terms"][k]["indices"] for k,row in meta["named_terms"].items())
    assert not any(name.endswith(".pred") and name.startswith("public/") for name in hashes)
    assert "48k" in (root/"active384.js").read_text(encoding="utf8")
    for stem,base in (("dozen384_exact","dozen384"),("dozen_exact","dozen")):
        exact=read(f"runs/single/{stem}.json")
        assert exact["analysis_sha256"]==hashes["bench/dozen_exact.py"]
        assert exact["model_sha256"]==hashes["models/named/"+base+".nnue"]
        assert exact["validation"]["positions"]==106199
    for stem in ("presearch_quality","dozen_quality","live384_quality","protect384_quality"):
        panel=read(f"runs/single/{stem}.json")
        assert panel["analysis_sha256"]==hashes[f"bench/{stem}.py"]
        assert panel["positions"]==len(panel["boards"])==500 and panel["judge_nodes"]==60000
        assert len({r["source"] for r in panel["boards"]})==500
        if stem=="protect384_quality":
            assert panel["off_parity"]==500 and panel["budget"]==16000
            assert set(panel["means"])=={"off","current","protect"}
            for mode,m in panel["means"].items():
                rows=[board["players"][mode] for board in panel["boards"]]
                assert m["protections"]==sum(r["protections"] for r in rows)
                assert m["forecasts"]==sum(r["calls"] for r in rows)
                assert m["acpl"]==sum(r["loss_cp"] for r in rows)/500
                assert all(r["nodes"]==16000 for r in rows)
        for name,expected in panel["sha256"].items():
            if not name.startswith(".rivals/stockfish-"):
                assert hashes[name]==expected,name
    directory=root/"runs/single"
    total=0
    known=set(hashes.values())
    for name,ids in (("trials",range(471,483)),("dozen",range(483,493)),("live384",range(493,497))):
        pgn=(directory/(name+".pgn")).read_text(encoding="utf-8-sig")
        counts=Counter(map(int,re.findall(r'^\[Event "OpenBench (\d+)"\]$',pgn,re.M)))
        with (directory/(name+".csv")).open(encoding="utf-8-sig",newline="") as source:
            rows=list(csv.DictReader(source))
        assert len(rows)==len(ids) and set(counts)==set(ids)=={int(r["id"]) for r in rows}
        for row in rows:
            i=int(row["id"])
            match=read(f"runs/match-{i}.json")
            result=match["results"]
            n=counts[i]
            assert i==result["id"] and not result["error"]
            assert n==result["games"]==int(row["games"])==match["config"]["games"]==2*len(match["pairs"])
            assert all(int(row[k])==result[k] for k in ("wins","draws","losses"))
            assert sum(result[k] for k in ("wins","draws","losses"))==n
            assert match["sha256"] and set(match["sha256"].values())<=known,i
            assert f"#{i} verified {n} legal games" in (directory/f"audit-{i}.txt").read_text(encoding="utf8")
            total+=n
    assert total==5220
    return total


def verify_workers():
    """Exercise the actual public pilot files. The general web suite also covers later models."""
    sys.path.insert(0,str(ROOT/"engine"))
    import chess.engine
    from test_web384 import call, positions, PROBES, BUDGET, WORKER, BENCH_WORKER, NET, BENCH_NET
    boards=list(positions())[:PROBES]
    assert len(boards)==64 and {b.turn for b in boards}=={True,False}
    active=(ROOT/"active384.js").read_text(encoding="utf8")
    inputs=[dict(type=op,fen=b.fen(),moves=[m.uci() for m in b.move_stack],nodes=BUDGET)
            for b in boards for op in ("evaluate","explain","go")]
    for url,model in ((WORKER,NET),(BENCH_WORKER,BENCH_NET)):
        assert url in active
        rows=call(inputs,url)
        with chess.engine.SimpleEngine.popen_uci(str(ROOT/"engine/jepa-384.exe")) as exe:
            exe.configure({"Mode":"tuned","Model":str(model),"Hash":16})
            for i,board in enumerate(boards):
                static,explain,play=rows[i*3:i*3+3]
                assert [r["type"] for r in (static,explain,play)]==["evaluation","explanation","bestmove"]
                info=play["info"]
                assert info["mode"]=="tuned" and info["predictions"]==0 and "forecast" not in info
                assert explain["model"]==url.split("=")[1] and len(explain["pieces"])==len(board.piece_map())
                result=exe.play(board,chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
                native=json.loads(result.info["string"].removeprefix("jepa "))
                for field in ("current","blendCp"):
                    assert info[field]==native[field]==static["info"][field]
                assert result.move.uci()==play["move"] and [m.uci() for m in result.info["pv"]]==info["pv"]
                assert all(info[k]==result.info[k] for k in ("nodes","depth","seldepth"))
                value=result.info["score"].pov(board.turn)
                assert (value.score(),value.mate())==(info["score"],info["mate"])
        print("Verified native and browser parity for",model.name,len(boards),"positions",flush=True)


def package():
    if not __debug__:
        raise RuntimeError("Run without Python optimization so all verification checks execute.")
    ARCHIVE.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ARCHIVE.parent) as tmp:
        stage=Path(tmp)/ARCHIVE.name
        hashes={}
        with ZipFile(stage,"w") as z:
            def add(name,data):
                if not data or re.search(rb"C:[/\\]Users[/\\]|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9]{20,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY",data):
                    raise ValueError(f"Empty file or possible private information in {name}")
                entry=ZipInfo(name,(1980,1,1,0,0,0))
                entry.create_system=3
                entry.external_attr=0o100644<<16
                z.writestr(entry,data,compress_type=ZIP_DEFLATED,compresslevel=4)
                hashes[name]=sha256(data).hexdigest()
            for name in members():
                p=ROOT/name
                if not p.resolve(strict=True).is_relative_to(ROOT):
                    raise ValueError(name)
                add(name,p.read_bytes())
            add("README.md",README.encode("utf8"))
            add("SHA256SUMS.txt","".join(f"{hashes[k]}  {k}\n" for k in sorted(hashes)).encode("utf8"))
        folder=Path(tmp)/"check"
        with ZipFile(stage) as z:
            assert len(z.infolist())==len(hashes) and z.testzip() is None
            z.extractall(folder)
        for name,expected in hashes.items():
            assert sha256((folder/name).read_bytes()).hexdigest()==expected,name
        games=verify(folder,hashes)
        subprocess.run(["node","--test","dozen.test.js","play-game.test.js"],cwd=folder,check=True,timeout=90)
        subprocess.run([sys.executable,"-B","bench/dozen_package.py","--check-workers"],
                       cwd=folder,check=True,timeout=120)
        for report in ("presearch_view","dozen_report","live384_view","selection"):
            subprocess.run([sys.executable,"-B",f"bench/{report}.py","--check"],cwd=folder,check=True,timeout=90)
        for test in ("test_presearch","test_order384"):
            subprocess.run([sys.executable,"-B",f"engine/{test}.py"],cwd=folder,check=True,timeout=120,
                       env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1"))
        stage.replace(ARCHIVE)
        print(f"Verified {len(IDS)} matches, {games:,} games and {len(hashes)} entries in {ARCHIVE.name} "
              f"({ARCHIVE.stat().st_size:,} bytes).",flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["--check-workers"]:
        if not __debug__:
            raise RuntimeError("Worker verification requires assertions enabled.")
        verify_workers()
    else:
        package()
