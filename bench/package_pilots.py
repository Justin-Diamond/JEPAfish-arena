"""Build the two research pilots from the workspace or verify an extracted package."""
import argparse
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "release/JEPA-experiments.zip"
PILOTS = (("first", "JEPA-first", "pred", "foresight"),
          ("boosted", "JEPA-Boosted", "boost", "boosted"))
MANIFEST = "SHA256SUMS.txt"


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def inputs():
    yield "LICENSE"
    yield "public/jepafish.png"
    yield "package.json"
    yield "package-lock.json"
    items = {
        "bench": """JEPA-first.md first_explorer.py boosted_explorer.py package_pilots.py
                    first_moves.py encoder_probe.py first_results.py boosted_results.py
                    v1_control.py conv_rating.py audit.py run.py openbench_local.py
                    strength.py speed.py influence.py combined.txt""",
        "training": "boosted.py first_nnue.py train.py prepare.py structure.py",
        "engine": """build.ps1 main.cpp nnue.hpp search.hpp boosted.hpp conv.hpp project.hpp
                     selective.hpp test_engine.py test_first.py test_boosted.py
                     vendor/chess.hpp vendor/LICENSE""",
        "runs/first": "probe.json moves.json encoder.json",
        "runs/boosted": "v1-results.json v1-audit.txt v1-timed.pgn",
    }
    for folder, names in items.items():
        for filename in names.split():
            yield folder + "/" + filename
    for folder, name, suffix, _ in PILOTS:
        yield f"engine/{name}.exe"
        for extension in ("json", "nnue", "nnue." + suffix):
            yield f"models/{name}.{extension}"
        for filename in ("games.pgn", "audit.txt", "results.json", "results.csv"):
            yield f"runs/{folder}/{filename}"


def verify(root):
    rows = (root / MANIFEST).read_text(encoding="ascii").splitlines()
    expected = set(inputs()) | {"JEPA-first.html", "JEPA-Boosted.html", "README.md"}
    require(len(expected) == len(rows), "Unexpected file count")
    for line in rows:
        checksum, filename = line.split("  ", 1)
        require(filename in expected, "Unexpected filename " + filename)
        expected.remove(filename)
        require(digest((root / filename).read_bytes()) == checksum, "Bad hash for " + filename)
    print(f"Verified {len(rows)} SHA-256 digests")

    for folder, name, suffix, _ in PILOTS:
        results = root / "runs" / folder
        summary = json.loads((results / "results.json").read_bytes())
        candidate = summary["candidate"]
        require(candidate["engine_sha256"] == digest((root / "engine" / (name + ".exe")).read_bytes()), name)
        html = (root / (name + ".html")).read_bytes()
        meta = json.loads((root / "models" / (name + ".json")).read_bytes())
        for ext, key in [("", "model_sha256"), ("." + suffix, "predictor_sha256" if suffix == "pred" else "boost_sha256")]:
            filename = name + ".nnue" + ext
            data = (root / "models" / filename).read_bytes()
            require(digest(data) == candidate[key] == meta["sha256"][filename], filename + " does not match the games")
            require(base64.b64encode(data) in html, "Stale viewer " + filename)
        pgn = (results / "games.pgn").read_bytes()
        require(summary["pgn_sha256"] == digest(pgn), "PGN hash mismatch")
        verify_scores(pgn, summary["matches"])
    reference = root / "runs/boosted"
    timed = [row for row in json.loads((reference / "v1-results.json").read_bytes()) if row["id"] == 379]
    verify_scores((reference / "v1-timed.pgn").read_bytes(), timed)


def verify_scores(pgn, matches):
    records = Counter()
    sides = {row["id"]: row["candidate"] for row in matches}
    for game in re.split(r"(?m)^\[Event ", pgn.decode("utf8"))[1:]:
        test = int(re.match(r'"OpenBench (\d+)"', game).group(1))
        tags = dict(re.findall(r'(?m)^\[(\w+) "([^"]*)"\]', game))
        result = tags["Result"]
        require(sides[test] in (tags["White"], tags["Black"]), "Missing candidate")
        require(result in ("1-0", "0-1", "1/2-1/2"), "Unfinished game")
        outcome = "draws" if result == "1/2-1/2" else (
            "wins" if (result == "1-0") == (tags["White"] == sides[test]) else "losses")
        records[test, outcome] += 1
    for row in matches:
        for key in ("wins", "draws", "losses"):
            require(records[row["id"], key] == row[key], f"PGN mismatch in test {row['id']}")
    print(f"Verified {sum(records.values())} PGN results")


def check_extracted(root):
    for _, name, _, mode in PILOTS:
        exe = root / "engine" / (name + ".exe")
        commands = "uci\nisready\nposition startpos\ngo nodes 8000\nucinewgame\nquit\n"
        output = subprocess.run([str(exe)], input=commands, cwd=root, text=True, check=True,
                                capture_output=True, timeout=30).stdout
        require(all(s in output for s in ("uciok", "readyok", '"mode":"' + mode + '"', "bestmove ")), output)
        require("ERROR" not in output, output)
        print(name, output.split("bestmove ")[-1].strip())
    # Run the trained-model test with its expected alias only in the temporary extraction.
    shutil.copyfile(root / "models/JEPA-Boosted.nnue", root / "models/baseline.nnue")
    for folder, *_ in PILOTS:
        subprocess.run([sys.executable, "-B", f"engine/test_{folder}.py"], cwd=root, check=True, timeout=90)


def package():
    import first_explorer
    import boosted_explorer

    files = {filename: (ROOT / filename).read_bytes() for filename in inputs()}
    files["README.md"] = (ROOT / "bench/JEPA-pilots.md").read_bytes()
    OUT.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="JEPA-pilots-") as scratch:
        work = Path(scratch)
        for viewer in (first_explorer, boosted_explorer):
            fresh = work / viewer.OUT.name
            viewer.build(out=fresh)
            files[fresh.name] = fresh.read_bytes()
        files[MANIFEST] = "".join(f"{digest(files[name])}  {name}\n" for name in sorted(files)).encode("ascii")
        temporary = work / OUT.name
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=7) as package_zip:
            for name, data in sorted(files.items()):
                package_zip.writestr(name, data)
        target = work / "extracted"
        with ZipFile(temporary) as package_zip:
            require(package_zip.testzip() is None, "ZIP CRC error")
            package_zip.extractall(target)
        verify(target)
        check_extracted(target)
        shutil.copyfile(temporary, OUT)
        require(digest(OUT.read_bytes()) == digest(temporary.read_bytes()), "Archive copy failed")
        print(OUT, OUT.stat().st_size, digest(OUT.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check extracted files without executing the engines")
    if parser.parse_args().verify:
        verify(ROOT)
    else:
        package()
