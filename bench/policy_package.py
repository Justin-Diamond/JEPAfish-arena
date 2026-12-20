"""Collect the three ordering experiments, joint calibration and replayable games."""
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs/policy"
ARCHIVE = ROOT / "release/JEPAfish-policy-lab.zip"
TEST_IDS = {
    "target": [383,384,385], "policy": list(range(386,393)),
    "focus": [393,394,398,399,400,401,417,418], "control": [395,396,397],
}


def verify_games(data, pg):
    """Match all PGN headers to the supplied IDs, color-pair schedules and results."""
    tests = {r["id"]: r for r in data["matches"]}
    manifests = {}
    for test, row in tests.items():
        trial = json.loads((ROOT / f"runs/match-{test}.json").read_bytes())
        cfg, result = trial["config"], trial["results"]
        assert not result["error"] and all(result[k] == row[k] for k in
                                           ("id", "games", "wins", "draws", "losses", "tc", "penta"))
        assert trial["sha256"] == row["hashes"]
        assert (cfg["dev_label"], cfg["base_label"]) == (row["candidate"], row["opponent"])
        assert cfg["tc"] == cfg["base_tc"] == "MT=20"
        assert cfg["hash"] == 16 and cfg["jobs"] == 12 and cfg["max_plies"] == 300 and cfg["no_adjudication"]
        paths = {"engine": ROOT/"engine"/cfg["engine"], "book": ROOT/"bench"/cfg["book"]}
        for side in ("dev", "base"):
            if cfg.get(side+"_engine"):
                if cfg[side+"_engine"] == "jepa.exe":
                    paths[side] = ROOT/"engine/jepa.exe"
            else:
                path = paths[side] = ROOT/"models"/cfg[side+"_model"]
                for suffix in ("policy", "pred"):
                    if side+"_"+suffix in trial["sha256"]:
                        paths[side+"_"+suffix] = path.with_suffix(".nnue."+suffix)
        for key, path in paths.items():
            assert sha256(path.read_bytes()).hexdigest() == trial["sha256"][key], path
        for name, digest in row.get("external_model_sha256_at_export", {}).items():
            assert Path(name).name == name
            assert sha256((ROOT/"models"/name).read_bytes()).hexdigest() == digest, name
        manifests[test] = trial
    seen, scores = set(), Counter()
    for block in re.split(r'(?m)(?=^\[Event ")', pg.decode("utf8").replace("\r\n", "\n")):
        if not block.strip():
            continue
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', block, re.M))
        test = int(headers["Event"].removeprefix("OpenBench "))
        row, trial = tests[test], manifests[test]
        i = int(headers["Round"]) - 1
        assert 0 <= i < row["games"] and (test, i) not in seen
        seen.add((test, i))
        sides = [row["candidate"], row["opponent"]]
        assert [headers["White"], headers["Black"]] == (sides[::-1] if i%2 else sides)
        pair = trial["pairs"][i//2]
        assert pair["opening"] == headers["Opening"] == trial["openings"][i//2]
        assert headers["SearchLimit"] == row["tc"] and block.split()[-1] == headers["Result"]
        white = {"1-0":1, "1/2-1/2":.5, "0-1":0}[headers["Result"]]
        score = 1-white if i%2 else white
        assert pair["dev_points"][i%2] == score
        scores[test,score] += 1
    assert len(seen) == data["games"]
    for test, row in tests.items():
        assert [scores[test,s] for s in (1,.5,0)] == [row["wins"],row["draws"],row["losses"]]


def records():
    rows = []
    for folder, ids in TEST_IDS.items():
        path = ROOT / "runs" / folder
        data = json.loads((path/"results.json").read_bytes())
        pg = (path/"games.pgn").read_bytes()
        assert sha256(pg).hexdigest()==data["pgn_sha256"]
        assert sorted(t["id"] for t in data["matches"]) == ids
        if folder == "focus":
            ladder, = data["calibrations"]
            comparison = json.loads((ROOT/"runs/control/focus-comparison.json").read_bytes())["policy"]
            assert sorted(ladder["ids"]) == sorted(comparison["ids"]) == [399,400,401]
            assert all(ladder[k] == comparison[k] for k in ("levels","elo","bootstrap_95","resamples","opening_pairs"))
        verify_games(data, pg)
        for r in data["matches"]:
            stats = r["telemetry"]["dev"]
            opponent = r["telemetry"]["base"]
            row = dict(test=r["id"], group=folder, candidate=r["candidate"], opponent=r["opponent"],
                       games=r["games"], wins=r["wins"], draws=r["draws"], losses=r["losses"],
                       score_percent=r["score_pct"], elo_difference=r["elo_delta"],
                       lower_95=r["paired_95"][0], upper_95=r["paired_95"][1],
                       depth=stats["mean_depth"], opponent_depth=opponent["mean_depth"],
                       milliseconds=stats["mean_wall_ms"], opponent_milliseconds=opponent["mean_wall_ms"],
                       uci_ms=stats["mean_uci_ms"], opponent_uci_ms=opponent["mean_uci_ms"],
                       nodes=stats["mean_nodes"], opponent_nodes=opponent["mean_nodes"],
                       moves=stats["moves"], opponent_moves=opponent["moves"],
                       calls=stats.get("mean_policy_calls"), candidates=stats.get("mean_policy_moves"),
                       policy_search_pct=stats.get("policy_search_pct"),
                       root_policy_searches=stats.get("root_policy_searches"),
                       opponent_calls=opponent.get("mean_policy_calls"),
                       opponent_candidates=opponent.get("mean_policy_moves"),
                       opponent_policy_search_pct=opponent.get("policy_search_pct"))
            assert row["games"]==row["wins"]+row["draws"]+row["losses"]
            rows.append(row)
    assert len({r["test"] for r in rows}) == len(rows) == 21
    assert sum(r["games"] for r in rows)==3800
    with (OUT/"comparisons.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(sorted(rows,key=lambda r:r["test"]))
    print("Verified",len(rows),"matches and",sum(r["games"] for r in rows),"games")


def files():
    for name in ("LICENSE","package.json","package-lock.json","public/jepafish.png"):
        yield name
    groups={
        "engine": """jepa.exe jepa-policy.exe jepa-focus.exe jepa-select.exe search.hpp selective.hpp
        policy.hpp main.cpp nnue.hpp project.hpp build.ps1 vendor/chess.hpp vendor/LICENSE
        test_engine.py test_selective.py test_first.py test_policy.py""",
        "training":"move_policy.py first_nnue.py holdout.py prepare.py download.py train.py structure.py",
        "bench":"""target_results.py policy_results.py policy_explorer.py first_explorer.py
        policy_quality.py policy_calibration.py policy_package.py move_quality.py move_quality.json
        target100.txt target400.txt final50.txt field.json run.py openbench_local.py audit.py
        openings.txt holdout.txt holdout-extra.txt combined.txt extension.txt field50.txt
        confirmation50.txt retest100.txt
        conv_rating.py strength.py influence.py speed.py acpl.py common.py championship.py""",
        "models":"""JEPA-policy.nnue JEPA-policy.nnue.policy JEPA-policy.json million-baseline.nnue
        JEPAfish-v1.nnue JEPAfish-v1.nnue.pred""",
        "runs/policy":"joint.bin direct.bin quality.json",
        "runs/focus":"quality.json",
        "runs/control":"focus-comparison.json"
    }
    for directory, names in groups.items():
        for name in names.split():
            yield directory+"/"+name
    for experiment, ids in TEST_IDS.items():
        yield f"runs/{experiment}/results.json"
        yield f"runs/{experiment}/games.pgn"
        for match in ids:
            yield f"runs/match-{match}.json"
            audit = f"runs/{experiment}/audit-{match}.txt"
            if match in (417,418) or (ROOT/audit).is_file():
                yield audit


def package():
    if not __debug__:
        raise RuntimeError("Run without -O so all archive checks are enabled")
    records()
    inputs={f:ROOT/f for f in files()}
    inputs.update({"README.md":ROOT/"bench/JEPA-policy.md", "comparisons.csv":OUT/"comparisons.csv",
                   "JEPA-policy.html":OUT/"JEPA-policy.html"})
    for name in ("README.md", "JEPA-policy.html"):
        if not inputs[name].is_file():
            inputs[name] = ROOT / name
    assert (ROOT/"models/JEPA-policy.nnue").read_bytes() == (ROOT/"models/JEPAfish-v1.nnue").read_bytes()
    html = inputs["JEPA-policy.html"].read_text(encoding="utf8")
    for name, digest in json.loads((ROOT/"models/JEPA-policy.json").read_bytes())["sha256"].items():
        assert sha256((ROOT/"models"/name).read_bytes()).hexdigest() == digest and digest in html
    assert not re.search(r'(?i)<(?:script|link|img)\b[^>]*\b(?:src|href)=["\']https?://', html)
    checks = []
    ARCHIVE.parent.mkdir(exist_ok=True)
    with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=6) as dst:
        for name, path in inputs.items():
            assert path.resolve().is_relative_to(ROOT) and ".." not in Path(name).parts
            content = path.read_bytes()
            dst.writestr(name,content)
            checks.append(sha256(content).hexdigest()+"  "+name)
        dst.writestr("SHA256SUMS.txt","\n".join(checks)+"\n")
    with tempfile.TemporaryDirectory() as folder, ZipFile(ARCHIVE) as src:
        assert src.testzip() is None
        src.extractall(folder)
        root = Path(folder)
        for line in checks:
            checksum, name = line.split("  ",1)
            assert sha256((root/name).read_bytes()).hexdigest()==checksum
        for approach, exe in (("policy","jepa-policy"),("focus","jepa-focus")):
            tested = json.loads((root/"runs"/approach/"results.json").read_bytes())["candidates"][0]
            engine = root/"engine"/(exe+".exe")
            assert sha256(engine.read_bytes()).hexdigest()==tested["engine_sha256"]
            for mode in ("policy","directpolicy","tuned"):
                commands = ("uci\nsetoption name Model value models/JEPA-policy.nnue\n"
                            f"setoption name Mode value {mode}\nisready\nposition startpos\n"
                            "go nodes 8000\nucinewgame\nquit\n")
                proc = run([str(engine)],cwd=root,input=commands,text=True,
                           capture_output=True,check=True,timeout=20)
                assert "ERROR" not in proc.stdout and "readyok" in proc.stdout
                assert re.search(r"bestmove [a-h][1-8][a-h][1-8]",proc.stdout)
                meta = json.loads(proc.stdout.split("info string jepa ")[1].splitlines()[0])
                assert meta["mode"]==mode
                assert (meta["policyCalls"]>0) if mode != "tuned" else (meta["policyCalls"]==0)
    print(ARCHIVE,ARCHIVE.stat().st_size,sha256(ARCHIVE.read_bytes()).hexdigest())


if __name__=="__main__":
    package()
