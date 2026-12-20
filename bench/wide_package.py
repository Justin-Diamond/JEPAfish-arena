"""Build the offline JEPAfish CNN package, or test available artifacts with --preflight."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import re
from struct import unpack
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs/wide"
NETS = ROOT / "models/conv-wide"
ARCHIVE = ROOT / "release/JEPAfish-CNN.zip"
MODELS = ("jepa", "direct", "capacity", "extra", "named")

# Only reviewed sources, binaries, model files and report artifacts are eligible.
# In particular, no raw training positions, feature caches, logs or local server files.
STATIC = {
    "": "LICENSE",
    "engine": """jepa-wide.exe jepa.exe build.ps1 main.cpp search.hpp nnue.hpp wide.hpp
        project.hpp vendor/chess.hpp vendor/LICENSE test_wide.py test_engine.py test_conv.py
        test_first.py test_boosted.py""",
    "training": """wide.py wide_probe.py extra_labels.py conv_pilot.py train.py structure.py
        prepare.py download.py holdout.py expand.py million.py million_data.py horizons.py
        refine.py prepare_fast.py prepare_fast.cpp""",
    "bench": """wide_package.py wide_results.py speed.py run.py audit.py openbench_local.py
        conv_rating.py strength.py target_results.py openings.txt combined.txt extension.txt
        final50.txt confirmation50.txt field50.txt holdout.txt holdout-extra.txt retest100.txt
        target100.txt target400.txt""",
    "models": """jepa.nnue jepa.nnue.pred jepa.json baseline.nnue baseline.json
        million-baseline.nnue million-baseline.json JEPAfish-v1.nnue JEPAfish-v1.nnue.pred
        million-jepa.json million-horizons.json""",
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def model_files(inputs, preflight):
    for name in MODELS:
        path = NETS / f"{name}.jpc"
        meta = path.with_suffix(".json")
        if preflight and not meta.is_file():
            print("Pending model", name)
            continue
        record = read(meta)
        check(record["sha256"] == digest(path), f"Wrong CNN digest for {name}")
        stored = record["evaluator_parameters"] + record.get("fixed_selector_entries", 0)
        check(record["kind"] == name and path.stat().st_size == 8 + 4 * stored,
              f"Wrong model metadata for {name}")
        if name == "named":
            check(stored == record["stored_evaluator_floats"] == 213065
                  and record["fixed_selector_entries"] == 4360, "Unexpected fixed selectors")
            head = unpack("<4905f", path.read_bytes()[-4905*4:])
            for i in range(8):
                row = head[(i+1)*544:(i+2)*544]
                check(row.count(0.) == 543 and row[536+i] == 1. and head[i-8] == 0.,
                      f"Invalid selector for named channel {536+i}")
        inputs.update([path, meta])
        if name != "direct":
            predictor = path.with_suffix(".predictor")
            check(digest(predictor) == record["predictor_sha256"] and
                  predictor.stat().st_size == 4 * record["training_only_predictor_parameters"],
                  f"Wrong training predictor for {name}")
            inputs.add(predictor)
    readout = NETS / "extra.readout"
    if not preflight or readout.exists():
        check(readout.stat().st_size == 264 * 4, "Unexpected auxiliary readout size")
        inputs.add(readout)
    for name in ("probe.json", "named-probe.json"):
        path = OUT / name
        if preflight and not path.exists():
            print("Pending probe", name)
            continue
        probe = read(path)
        for model, row in probe.get("models", {}).items():
            check(model in MODELS and digest(NETS / f"{model}.jpc") == row["sha256"],
                  f"Stale probe for {model}")
            if "readout_sha256" in row:
                check(row["readout_sha256"] == digest(readout), "Stale auxiliary readout")
        inputs.add(path)


def verify_trial(root, row):
    test = row["id"]
    trial = read(root / f"runs/match-{test}.json")
    c, r, h = trial["config"], trial["results"], trial["sha256"]
    check(not r["error"] and h == row["hashes"] and all(r[k] == row[k] for k in
          ("id", "games", "tc", "wins", "draws", "losses", "penta")), f"Stale test #{test}")
    check(r["games"] == 2 * len(trial["pairs"]) == c["games"] and c["tc"] == c["base_tc"] == r["tc"],
          f"Partial or mismatched test #{test}")
    book = root / "bench" / c["book"]
    check(digest(book) == h["book"], f"Book digest differs in #{test}")
    names = [line.partition("|")[0].strip() for line in book.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.startswith("#")]
    random.Random(c["seed"]).shuffle(names)
    check(names[:r["games"]//2] == trial["openings"], f"Opening sample mismatch in #{test}")
    for side, label in (("dev", "candidate"), ("base", "opponent")):
        p = row["players"][side]
        engine = root / "engine" / p["engine"]
        check(p["engine"] == c[side+"_engine"] and digest(engine) == p["engine_sha256"] == h[side],
              f"Engine digest differs in #{test}")
        opts = c[side+"_config"]
        check(opts == p["options"] and row[label] == c[side+"_label"], f"UCI settings differ in #{test}")
        model = root / "models" / p["model"]
        check(model.name in p["weights_sha256_at_export"], f"Missing weight hash for #{test}")
        for name, checksum in p["weights_sha256_at_export"].items():
            check(digest(model.parent / name) == checksum, f"Weight digest differs for {name}")
        if "EvalFile" in opts:
            check(digest(model) == h[side+"_EvalFile"], f"EvalFile mismatch in #{test}")
        stats = row["telemetry"][side]
        check(stats["total_nodes"] == sum(pair[side+"_nodes"] for pair in trial["pairs"])
              and stats["total_uci_ms"] == sum(pair[side+"_uci_ms"] for pair in trial["pairs"]),
              f"Search totals mismatch in #{test}")
    return trial


def verify_results(root):
    folder = root / "runs/wide"
    results = read(folder / "results.json")
    rows = {r["id"]: r for r in results["matches"]}
    check(rows and len(rows) == len(results["matches"]), "Missing or repeated test IDs")
    trials = {t: verify_trial(root, r) for t, r in rows.items()}
    with (folder / "results.csv").open(encoding="utf-8-sig", newline="") as handle:
        table = list(csv.DictReader(handle))
    check([int(r["id"]) for r in table] == list(rows), "CSV test IDs differ")
    for entry in table:
        row = rows[int(entry["id"])]
        check(all(entry[k] == str(row[k]) for k in ("tc", "candidate", "opponent", "games", "wins",
                  "draws", "losses", "score_pct")), f"CSV mismatch for #{row['id']}")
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


def verify_moves(root):
    report = read(root/"runs/wide/moves.json")
    for key, name in (("book", "bench/combined.txt"), ("model", "models/conv-wide/named.jpc"),
                      ("binary", "engine/jepa-wide.exe")):
        check(digest(root/name) == report[key+"_sha256"], f"Move intervention {key} changed")
    rows = report["examples"]
    check(len(rows) == len({r["fen"] for r in rows}) == report["positions"], "Move sample differs")
    check(set(report["changed_moves"]) == set(report["columns_start_stop"]), "Missing intervention")
    for name, expected in report["changed_moves"].items():
        changes = sum(r["searches"][name]["bestmove"] != r["searches"]["intact"]["bestmove"] for r in rows)
        check(changes == expected, f"Wrong change count for {name}")
    print("Verified", len(rows), "positions in the move intervention")


def files(preflight):
    inputs = {ROOT / folder / name for folder, names in STATIC.items() for name in names.split()}
    model_files(inputs, preflight)
    for path in (ROOT/"bench/wide_moves.py", OUT/"moves.json"):
        if path.exists() or not preflight:
            inputs.add(path)
    if (OUT/"native-tests.txt").is_file():
        inputs.add(OUT/"native-tests.txt")
    report = ROOT / "bench/JEPA-CNN.md"
    if report.exists() or not preflight:
        inputs.add(report)
    explorer, page = ROOT / "bench/wide_explorer.py", OUT / "Concepts.html"
    if explorer.exists():
        inputs.update([explorer, ROOT/"bench/first_explorer.py", ROOT/"public/jepafish.png",
                       ROOT/"package.json", ROOT/"package-lock.json"])
    if page.exists():
        html = page.read_text(encoding="utf8")
        check(not re.search(r'(?i)<(?:script|link|img)\b[^>]*\b(?:src|href)=["\']https?://', html),
              "Explorer requires external assets")
        for name in ("named.jpc", "named.predictor"):
            check(digest(NETS/name) in html, f"Stale explorer weights for {name}")
        inputs.add(page)
    if not preflight or (OUT/"results.json").exists():
        inputs.update(OUT / name for name in ("games.pgn", "results.csv", "results.json"))
        inputs.update(p for p in OUT.glob("audit*.txt") if re.fullmatch(r"audit[\w.-]*\.txt", p.name))
        for row in read(OUT / "results.json")["matches"]:
            inputs.add(ROOT / f"runs/match-{int(row['id'])}.json")
            if row["players"]["base"]["engine"] == "JEPA-first.exe":
                inputs.update([ROOT/"engine/JEPA-first.exe", ROOT/"training/first_nnue.py",
                               ROOT/"models/JEPA-first.nnue", ROOT/"models/JEPA-first.nnue.pred",
                               ROOT/"models/JEPA-first.json"])
            if row["players"]["base"]["engine"] == "jepa-conv.exe":
                inputs.update([ROOT/"engine/jepa-conv.exe", ROOT/"engine/conv.hpp",
                               ROOT/"training/conv_concepts.py", ROOT/"models/conv-pilot/concept.jpc"])
    paths = {p.relative_to(ROOT).as_posix(): p for p in sorted(inputs)}
    if report in inputs:
        paths["README.md"] = report
    if page in inputs:
        paths["Concepts.html"] = page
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
        if "runs/wide/results.json" in paths:
            verify_results(root)
        if "runs/wide/moves.json" in paths:
            verify_moves(root)
        for net in sorted((root/"models/conv-wide").glob("*.jpc")):
            for mode in ("conv", "blended"):
                commands = (f"uci\nsetoption name EvalFile value models/conv-wide/{net.name}\n"
                            f"setoption name Mode value {mode}\nisready\nposition startpos\n"
                            "go nodes 100\nucinewgame\nquit\n")
                proc = subprocess.run([str(root/"engine/jepa-wide.exe")], cwd=root, input=commands,
                                      capture_output=True, text=True, check=True, timeout=20)
                check("ERROR" not in proc.stdout and "readyok" in proc.stdout and
                      re.search(r"bestmove [a-h][1-8][a-h][1-8]", proc.stdout), f"UCI failed for {net.name}")
                meta = json.loads(proc.stdout.split("info string jepa ")[1].splitlines()[0])
                check(meta["mode"] == mode and len(meta["current"]) == 4, f"Bad report for {net.name}")
            print("Verified both UCI modes for", net.name)
        subprocess.run([sys.executable, "-B", "engine/test_wide.py"], cwd=root, check=True, timeout=120,
                       env=dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1"))
        print("Verified", len(paths), "files including explorer" if "Concepts.html" in paths
              else "files without explorer")
        if preflight:
            print("Preflight only. No release written.")
        else:
            archive.replace(ARCHIVE)
            print(ARCHIVE, ARCHIVE.stat().st_size, digest(ARCHIVE))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true", help="Test available files in a temporary ZIP only")
    package(parser.parse_args().preflight)
