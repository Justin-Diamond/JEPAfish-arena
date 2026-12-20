"""Package the audited JEPAfish scaling pilots. --preflight only tests available files."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
from scale_results import ROOT, OUT, MODELS, digest, verify, csv_row, require as check

ARCHIVE = ROOT / "release/JEPAfish-scale.zip"
NETS = ROOT / "models/scale"
STATIC = {
    "": "LICENSE package.json package-lock.json",
    "public": "jepafish.png",
    "engine": """build.ps1 main.cpp search.hpp nnue.hpp policy.hpp selective.hpp project.hpp
        vendor/chess.hpp vendor/LICENSE test_scale.py test_policy.py test_engine.py test_first.py test_712.py
        test_horizon.py test_conv.py test_boosted.py test_wide.py wide.hpp horizon.hpp named.hpp
        jepa-horizon.exe jepa-grid712.exe jepa-named.exe""",
    "training": """scale.py scale_policy.py scale_ablation.py scale_sparse.py delta6.py move_policy.py first_nnue.py train.py
        holdout.py prepare.py download.py structure.py scale_named.py named_compare.py test_named.py
        classic48.py horizons.py refine.py horizon_encoder.py horizon_policy.py wide.py conv_pilot.py""",
    "models": """JEPA-policy.nnue JEPA-policy.nnue.policy JEPA-policy.json JEPAfish-v1.nnue JEPAfish-v1.nnue.pred
        million-baseline.nnue million-baseline.json""",
    "runs/policy": "direct.bin joint.bin",
    "models/horizon": """grid712.jpc grid712.bin grid712.json grid712.predictor
        cnn712.nnue cnn712.nnue.policy cnn712.json predictor6.bin predictor7.bin""",
    "models/named": "named712.json named712.nnue named712.predictor",
    "models/classic48": """classic48.json JEPAfish-v1.nnue JEPAfish-v1.nnue.pred JEPAfish-v1.exe
        forecast4.bin forecast6.bin forecast8.bin""",
    "release/JEPAfish-v1": "JEPAfish-v1.exe JEPAfish-v1.nnue JEPAfish-v1.nnue.pred",
    "runs/named": "Concepts.html compare.json",
    "runs/horizon": """Matches.html quality.json classic-quality.json matched-quality.json
        games.pgn results.csv results.json""",
    "bench": """scale_package.py scale_results.py policy_results.py run.py audit.py openbench_local.py
        conv_rating.py strength.py target100.txt target400.txt combined.txt speed.py
        delta_explorer.py first_explorer.py delta_quality.py move_quality.json move_quality.py
        influence.py acpl.py common.py championship.py field.json scale_summary.py
        scale_chart.py scale_viewer.py scale_league.py scale_cost.py scale_cost.cpp
        horizon_quality.py horizon_classic.py horizon_matched.py horizon_matches.py horizon_results.py
        horizon_viewer.py named_viewer.py horizon_paper.py JEPA-712.md""",
}


def read(path):
    return json.loads(path.read_bytes())


def model_files(inputs, preflight):
    for path in NETS.iterdir():
        if path.is_file() and path.suffix in {".json", ".predictor", ".nnue", ".policy", ".decoder"}:
            inputs.add(path)
    for binary, names in MODELS.items():
        exe = ROOT/"engine"/binary
        if exe.exists() or not preflight:
            inputs.add(exe)
        for name in sorted(names - {"JEPA-policy","million-baseline"}):
            net, meta = NETS/(name+".nnue"), NETS/(name+".json")
            if preflight and not meta.exists():
                print("Pending", name)
                continue
            data = read(meta)
            inputs.update((net, meta))
            if name.startswith(("large-", "medium-", "small-")):
                check(data["kind"] == name and data["sha256"] == digest(net)
                      and net.stat().st_size == 4*data["evaluator_parameters"], f"Stale model {name}")
                if data["training_only_predictor_parameters"]:
                    predictor = net.with_suffix(".predictor")
                    check(digest(predictor) == data["predictor_sha256"] and
                          predictor.stat().st_size == 4*data["training_only_predictor_parameters"],
                          f"Stale predictor {name}")
                    inputs.add(predictor)
            else:
                policy = net.with_suffix(".nnue.policy")
                inputs.add(policy)
                check(digest(net) == digest(ROOT/"models/JEPAfish-v1.nnue"), f"Changed encoder in {name}")
                check(policy.stat().st_size == {"policy200":1026624,"delta6":71328,"delta2":71328}.get(name,165120),
                      f"Wrong policy size for {name}")
                check(data["sha256"] == {p.name:digest(p) for p in (net, policy)}, f"Stale policy {name}")
                if name.startswith("policy"):
                    check(data["predictor_before_decoder_sha256"] == data["predictor_after_decoder_sha256"],
                          f"Predictor changed while training decoder for {name}")
                elif name.startswith("delta"):
                    check(data["horizon"] == int(name[-1]) and data["policy_floats"] == 17832,
                          f"Wrong horizon or shape for {name}")
                else:
                    check((data["policy"], data["directpolicy"]) == ("delta6", "delta2"),
                          "Incorrect folded policy ordering")


def verify_trial(root, row):
    test = row["id"]
    trial = read(root/f"runs/match-{test}.json")
    c, r = trial["config"], trial["results"]
    check(not r["error"] and trial["sha256"] == row["hashes"] and all(r[k] == row[k] for k in
          ("id","games","tc","wins","draws","losses","penta")), f"Stale test #{test}")
    check(r["games"] == 2*len(trial["pairs"]) == c["games"] and c["tc"] == r["tc"],
          f"Partial test #{test}")
    check(verify(trial, root) == row["players"], f"Engine or configuration changed in #{test}")
    for side, label in (("dev","candidate"), ("base","opponent")):
        check(row[label] == c[side+"_label"], f"Wrong player in #{test}")
        stats = row["telemetry"][side]
        check(stats["total_nodes"] == sum(p[side+"_nodes"] for p in trial["pairs"])
              and stats["total_uci_ms"] == sum(p[side+"_uci_ms"] for p in trial["pairs"])
              and stats["total_wall_ms"] == round(sum(p[side+"_wall_ns"] for p in trial["pairs"])/1e6,3),
              f"Search totals differ in #{test}")
    return trial


def verify_results(root):
    folder = root / "runs/scale"
    results = read(folder / "results.json")
    rows = {r["id"]: r for r in results["matches"]}
    check(rows and len(rows) == len(results["matches"]), "Missing or repeated test IDs")
    trials = {t: verify_trial(root, r) for t, r in rows.items()}
    with (folder / "results.csv").open(encoding="utf-8-sig", newline="") as handle:
        table = list(csv.DictReader(handle))
    check([int(r["id"]) for r in table] == list(rows), "CSV test IDs differ")
    for entry in table:
        row = rows[int(entry["id"])]
        check(entry == {k:"" if v is None else str(v) for k,v in csv_row(row).items()},
              f"CSV mismatch for #{row['id']}")
    audit = set()
    for path in folder.glob("audit*.txt"):
        text = path.read_bytes()
        text = text.decode("utf-16" if text.startswith(b"\xff\xfe") else "utf-8-sig")
        for test, n in re.findall(r"#(\d+) verified (\d+) legal games", text):
            audit.add((int(test), int(n)))
    missing = [t for t, r in rows.items() if (t, r["games"]) not in audit]
    check(not missing, f"Missing audit confirmations for {missing}")
    pgn = folder / "games.pgn"
    check(digest(pgn) == results["pgn_sha256"], "PGN digest changed")
    seen, scores = set(), Counter()
    for block in re.split(r'(?m)(?=^\[Event ")', pgn.read_text(encoding="utf8")):
        if not block.strip():
            continue
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', block, re.M))
        t = int(headers["Event"].removeprefix("OpenBench "))
        i = int(headers["Round"]) - 1
        r, trial = rows[t], trials[t]
        check(0 <= i < r["games"] and (t, i) not in seen, "Repeated or invalid PGN round")
        seen.add((t, i))
        pair = trial["pairs"][i//2]
        players = [r["candidate"], r["opponent"]]
        check([headers["White"], headers["Black"]] == (players[::-1] if i%2 else players)
              and pair["opening"] == headers["Opening"] == trial["openings"][i//2]
              and headers["SearchLimit"] == r["tc"] and block.split()[-1] == headers["Result"],
              f"Incorrect PGN header in #{t} round {i+1}")
        white = {"1-0":1, "1/2-1/2":.5, "0-1":0}[headers["Result"]]
        score = 1-white if i%2 else white
        check(score == pair["dev_points"][i%2], f"PGN result mismatch in #{t} round {i+1}")
        scores[t,score] += 1
    check(len(seen) == results["games"], "Incomplete PGN set")
    for t, row in rows.items():
        check([scores[t,s] for s in (1,.5,0)] == [row["wins"],row["draws"],row["losses"]]
              and row["games"] == sum(scores[t,s] for s in (1,.5,0)), f"Record mismatch for #{t}")
    print("Verified", len(rows), "tests and", len(seen), "games")


def files(preflight):
    inputs = {ROOT/folder/name for folder, names in STATIC.items() for name in names.split()}
    for pattern in ("test_scale*.py","test_delta*.py","*delta*.hpp"):
        inputs.update((ROOT/"engine").glob(pattern))
    from horizon_results import SERIES
    for n in SERIES:
        inputs.update((ROOT/f"runs/match-{n}.json", ROOT/f"runs/horizon/audit-{n}.txt"))
    model_files(inputs, preflight)
    report = ROOT/"bench/JEPA-scale.md"
    inputs.add(report)
    inputs.update(OUT/name for name in ("Forecast.html", "quality.json", "summary.json",
                  "Scale.html", "RoundRobin.html", "league.json", "league.pgn", "eval-cost.json",
                  "ablation.json", "sparse.json"))
    if (OUT/"cost-quiet.json").is_file():
        inputs.add(OUT/"cost-quiet.json")
    for path in (OUT/"native-tests.txt", OUT/"tests.txt", OUT/"cost.json",
                 ROOT/"bench/delta_cost.cpp", ROOT/"bench/delta_cost.py"):
        if path.exists():
            inputs.add(path)
    if not preflight or (OUT/"results.json").is_file():
        inputs.update(OUT/name for name in ("games.pgn","results.csv","results.json"))
        inputs.update(p for p in OUT.glob("audit*.txt") if re.fullmatch(r"audit[\w.-]*\.txt", p.name))
        for row in read(OUT/"results.json")["matches"]:
            inputs.add(ROOT/f"runs/match-{int(row['id'])}.json")
            book = row["book"]
            check(re.fullmatch(r"[\w.-]+\.txt", book), "Unexpected book path")
            inputs.add(ROOT/"bench"/book)
    if preflight:
        print("Pending sources", [p.name for p in inputs if not p.is_file()])
        inputs = {p for p in inputs if p.is_file()}
    paths = {p.relative_to(ROOT).as_posix():p for p in sorted(inputs)}
    if report in inputs:
        paths["Width.md"] = report
    comparison=ROOT/"bench/JEPA-712.md"
    if comparison in inputs:
        paths["README.md"]=comparison
    for view in ("runs/named/Concepts.html","runs/horizon/Matches.html"):
        if ROOT/view in inputs:
            paths[Path(view).name]=ROOT/view
    for view in ("Forecast.html", "Scale.html", "RoundRobin.html"):
        if (OUT/view) in inputs:
            paths[view] = OUT/view
    if (OUT/"league.json") in inputs:
        league = read(OUT/"league.json")
        check(not league["preview"] and league["games"] == 1500 and len(league["matches"]) == 15
              and len(league["standings"]) == 6 and league["sha256"] == digest(OUT/"league.pgn"),
              "Incomplete round robin")
        check(all(e["wins"]+e["draws"]+e["losses"] == 500 for e in league["standings"])
              and sum(e["points"] for e in league["standings"]) == league["games"],
              "Invalid round-robin scores")
    if (OUT/"quality.json") in inputs:
        quality = read(OUT/"quality.json")
        for path in ("engine/jepa-delta.exe", "models/scale/delta6.nnue", "models/scale/delta6.nnue.policy",
                     "bench/move_quality.json","bench/delta_quality.py"):
            check(quality["sha256"][Path(path).name] == digest(ROOT/path), "Stale judge sample")
        check(quality["positions"] == len(quality["boards"]) == 500, "Invalid judge sample")
    return paths


def package(preflight=False):
    paths = files(preflight)
    if not preflight:
        ARCHIVE.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=None if preflight else ARCHIVE.parent) as temp:
        folder = Path(temp)
        archive = folder / ARCHIVE.name
        with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=6) as dst:
            checks = []
            for name, path in paths.items():
                check(path.resolve().is_relative_to(ROOT) and ".." not in Path(name).parts, "Unsafe path")
                raw = path.read_bytes()
                if name in ("README.md","Width.md"):
                    raw = raw.replace(b"(../runs/", b"(runs/").replace(b"(JEPA-scale.md)", b"(Width.md)")
                check(not re.search(rb"ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9]{20,}|"
                                    rb"-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY|AKIA[A-Z0-9]{16}|"
                                    rb"C:[/\\]Users[/\\]", raw), f"Private material in {name}")
                dst.writestr(name, raw)
                checks.append(sha256(raw).hexdigest()+"  "+name)
            dst.writestr("SHA256SUMS.txt", "\n".join(checks)+"\n")
        root = folder / "unpacked"
        with ZipFile(archive) as src:
            check(src.testzip() is None and len(src.namelist()) == len(paths)+1, "Damaged archive")
            src.extractall(root)
        for line in (root/"SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
            checksum, name = line.split("  ",1)
            check(digest(root/name) == checksum, f"Corrupt file {name}")
        if "runs/scale/results.json" in paths:
            verify_results(root)
        if not preflight:
            from horizon_results import verify as verify_horizon
            verify_horizon(root)
            for test in ("test_scale.py","test_delta.py","test_712.py","test_horizon.py"):
                subprocess.run([sys.executable, "-B", "engine/"+test], cwd=root, check=True, timeout=120,
                               env=dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1"))
        print("Verified", len(paths), "files")
        if preflight:
            print("Preflight only. No release written.")
        else:
            archive.replace(ARCHIVE)
            print(ARCHIVE, ARCHIVE.stat().st_size, digest(ARCHIVE))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true", help="Test available files in a temporary ZIP only")
    package(parser.parse_args().preflight)
