"""Build fresh paired books and summarize explicit, audited JEPAfish target trials."""
import argparse
from collections import Counter
import io
from itertools import islice
import json
import random
import re
import sys

import chess
from conv_rating import RUNS, calibration, match, require
from openbench_local import ROOT, digest

OUT = RUNS / "target"
BOOKS = {"target100.txt": 50, "target400.txt": 200}
MODEL = "JEPAfish-v1.nnue"
ENGINE = "jepa-select.exe"
SOURCE = "https://database.lichess.org/standard/lichess_db_standard_rated_2016-03.pgn.zst"


def build_books():
    """March 2016 precedes all training months. No downloads are saved."""
    import requests
    import zstandard
    sys.path.insert(0, str(ROOT / "training"))
    from holdout import ANNOTATION, Candidate, NAMES, QUOTAS, REPLIES, key, pilot_positions

    folder = ROOT / "bench"
    used = pilot_positions()
    eighth = set()
    for path in folder.glob("*.txt"):
        if path.name in BOOKS:
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "|" not in line or line.startswith("#"):
                continue
            board = chess.Board()
            for ply, san in enumerate(line.split("|")[1].split(), 1):
                board.push_san(san)
                if ply == 8:
                    eighth.add(key(board))
            used.add(key(board))
    # Same game, move, evaluation and equal-material filters as training/holdout.py.
    pool = []
    with requests.get(SOURCE, stream=True, timeout=90) as response:
        response.raise_for_status()
        stream = zstandard.ZstdDecompressor().stream_reader(response.raw)
        lines = io.TextIOWrapper(stream, encoding="utf8", errors="ignore")
        annotated = (line for line in lines if line.startswith("1. ") and line.count("[%eval") >= 22)
        for source, line in enumerate(islice(annotated, 4000), 1):
            board = chess.Board()
            moves, positions, values = [], [], []
            for token in islice(ANNOTATION.finditer(line), 16):
                san, raw = token.groups()
                if "?" in san or "#" in raw or abs(float(raw)) > .85:
                    break
                san = san.rstrip("!")
                if (not moves and san not in QUOTAS) or (len(moves) == 1 and san not in REPLIES):
                    break
                try:
                    board.push_san(san)
                except ValueError:
                    break
                moves.append(san)
                positions.append(key(board))
                values.append(float(raw))
                if len(moves) < 10 or max(map(abs, values[-2:])) > .30:
                    continue
                if positions[-1] in used or positions[7] in eighth or board.is_check() or board.is_game_over():
                    continue
                if any(len(board.pieces(p, True)) != len(board.pieces(p, False)) for p in chess.PIECE_TYPES):
                    continue
                pool.append(Candidate(source, tuple(moves), tuple(positions), *values[-2:]))
    # Balance the side to move and diversify replies without consulting any engine results.
    games, books = set(), {}
    for name, n in BOOKS.items():
        repeats, lines = Counter(), []
        for i in range(n):
            choices = (c for c in pool if c.source not in games and c.positions[7] not in eighth
                       and c.positions[-1] not in used)
            c = min(choices, key=lambda c: (len(c.moves) % 2 != i % 2,
                    .04 * repeats[c.moves[:2]] + abs(c.score) + abs(c.previous) + abs(c.previous - c.score),
                    c.source))
            games.add(c.source)
            eighth.add(c.positions[7])
            used.add(c.positions[-1])
            repeats[c.moves[:2]] += 1
            reply = " ".join(c.moves[:2])
            title = NAMES.get(reply, NAMES.get(c.moves[0], reply))
            lines.append(f"M1603-{c.source:04} {title} | {' '.join(c.moves)}")
        books[folder / name] = "\n".join(lines) + "\n"
    for path, text in books.items():
        if path.exists():
            require(path.read_text(encoding="utf8") == text, f"Refusing to replace {path.name}")
        else:
            path.write_text(text, encoding="utf8", newline="\n")
        print(path.name, digest(path))


def verify(trial):
    c, sha = trial["config"], trial["sha256"]
    require(c.get("dev_model") == MODEL and c["engine"] == ENGINE and not c.get("dev_engine"),
            "Expected the selective engine and published JEPAfish model")
    model = ROOT / "models" / MODEL
    book = ROOT / "bench" / c["book"]
    files = dict(engine=ROOT / "engine" / ENGINE, dev=model, dev_pred=model.with_suffix(".nnue.pred"), book=book)
    for key in ("dev", "dev_pred"):
        require(sha[key] == digest(ROOT / "public/engine" / files[key].name), "Weights differ from publication")
    starts = [line.partition("|")[0].strip() for line in book.read_text(encoding="utf-8-sig").splitlines()
              if line.strip() and not line.startswith("#")]
    random.Random(c["seed"]).shuffle(starts)
    require(starts[:c["games"] // 2] == trial["openings"], "Opening schedule differs from book and seed")
    if c.get("base_engine"):
        name = c["base_engine"]
        paths = [ROOT / "engine" / name, *(ROOT / ".rivals").glob("*/" + name)]
        exe = next((p for p in paths if p.is_file() and digest(p) == sha["base"]), None)
        require(c["base_mode"] == "external" and exe is not None, f"Unknown external player {name}")
        files["base"] = exe
        if "base_bin" in sha:
            files["base_bin"] = exe.with_suffix(".bin")
        opts = c.get("base_config", {})
        for key, value in opts.items():
            if "base_" + key in sha:
                files["base_" + key] = exe.parent / value
        if name == "jepa.exe" and "Model" in opts:
            # This UCI option was not independently hashed by the external worker.
            # Check that the old search binary and candidate refer to the same files.
            require((exe.parent / opts["Model"]).resolve() == model.resolve(), "Different JEPAfish control model")
    else:
        files["base"] = ROOT / "models" / c["base_model"]
        for ext in ("pred", "add", "boost"):
            sidecar = files["base"].with_suffix(".nnue." + ext)
            if sidecar.exists():
                files["base_" + ext] = sidecar
    require(set(files) == set(sha), f"Unexpected manifest keys {set(files) ^ set(sha)}")
    for name, path in files.items():
        require(path.is_file() and digest(path) == sha[name], f"Missing or changed {name} file {path.name}")
    return dict(model=MODEL, engine=ENGINE, engine_sha256=sha["engine"], model_sha256=sha["dev"],
                predictor_sha256=sha["dev_pred"], hash_mb=c["hash"],
                weights_bytes=files["dev"].stat().st_size + files["dev_pred"].stat().st_size,
                executable_bytes=files["engine"].stat().st_size)


def replays(trial, row):
    cfg = trial["config"]
    counts = {"dev": Counter(), "base": Counter()}
    reasons, pgns = Counter(), []
    for n in range(1, row["games"] + 1):
        path = RUNS / "replays" / f"{row['id']}-{n}.json"
        replay = json.loads(path.read_bytes())
        pgn = replay["pgn"].strip()
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', pgn, flags=re.M))
        require(headers["Round"] == str(n) and headers["SearchLimit"] == row["tc"],
                f"Wrong round or time control in {path.name}")
        reasons[headers["Termination"]] += 1
        pgns.append(pgn)
        for ply, frame in enumerate(replay["frames"][:-1]):
            entry = frame["engines"][ply % 2]
            if not entry:
                continue
            side = "dev" if ply % 2 == (n - 1) % 2 else "base"
            mode = cfg[side + "_mode"]
            require(entry["mode"] == mode, f"Wrong mode in {path.name} at ply {ply}")
            if cfg.get(side + "_model") != MODEL:
                continue
            c = counts[side]
            h = entry["horizon"]
            require(h in (4, 6, 8), f"Invalid horizon in {path.name}")
            if mode in ("allocate", "currentorder"):
                future = mode == "allocate"
                require(entry["prioritySource"] == ("forecast" if future else "current")
                        and (entry["predictions"] > 0 if future else entry["predictions"] == 0)
                        and "forecastBiasCp" not in entry, f"Incorrect priority in {path.name}")
            c[h] += 1
            c["forecasts"] += entry["predictions"]
    for side, c in counts.items():
        if not c:
            continue
        stats = row["telemetry"][side]
        n = stats["moves"]
        require(n == sum(c[h] for h in (4, 6, 8)), "Missing horizon readings")
        stats.update(horizons={str(h): c[h] for h in (4, 6, 8)}, search_forecasts=c["forecasts"],
                     mean_search_forecasts=round(c["forecasts"] / n, 3))
    row.update(terminations=dict(reasons), hashes=trial["sha256"], mode=cfg["dev_mode"],
               opponent_mode=cfg["base_mode"], opponent_options=cfg.get("base_config", {}),
               book=cfg["book"], seed=cfg["seed"], jobs=cfg["jobs"], max_plies=cfg["max_plies"],
               no_adjudication=cfg["no_adjudication"])
    return pgns


def collect(ids):
    require(ids and len(set(ids)) == len(ids), "Supply distinct test IDs")
    candidate = None
    ladder, matches, games = [], [], []
    for test in ids:
        trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
        identity = verify(trial)
        require(candidate is None or identity == candidate, "Candidate changed between matches")
        candidate = identity
        row = match(test, trial)
        require(row["telemetry"], f"Missing replays for #{test}")
        games.extend(replays(trial, row))
        matches.append(row)
        cfg, opts = trial["config"], row["opponent_options"]
        if (cfg.get("base_uci", {}).get("name") == "Stockfish 19"
                and opts.get("UCI_LimitStrength") is True and "UCI_Elo" in opts):
            require(not ladder or cfg["dev_mode"] == ladder[0]["config"]["dev_mode"],
                    "Cannot calibrate multiple candidate modes together")
            ladder.append(trial)
        dev = row["telemetry"]["dev"]
        print(f"#{test} {row['mode']} vs {row['opponent']} {row['tc']} "
              f"{row['wins']}-{row['draws']}-{row['losses']} {row['score_pct']}% "
              f"Elo delta {row['elo_delta']} {row['paired_95']} "
              f"depth {dev['mean_depth']} wall ms {dev['mean_wall_ms']}")
    fit = None
    if ladder:
        fit = calibration(ladder)
        cfg = ladder[0]["config"]
        fit.update(mode=cfg["dev_mode"], tc=cfg["tc"], jobs=cfg["jobs"], book=cfg["book"])
        print("Stockfish 19 local calibration", fit)
    return dict(candidate=candidate, games=len(games), matches=matches, calibration=fit,
                target_books=dict(source=SOURCE, starts=BOOKS, sample="First 4,000 lines with at least 22 "
                                  "annotations. Unique source games, eighth-ply positions and opening endpoints."),
                note="Each match is candidate-relative. Only limited Stockfish 19 levels enter the local "
                     "fit. Its interval resamples whole openings across levels, preserving color pairs. "
                     "It does not account for calibration bias or selection of search settings."), games


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", type=int)
    parser.add_argument("--build-books", action="store_true", help="Reproduce March 2016 test books only")
    args = parser.parse_args()
    if args.build_books:
        require(not args.ids, "Generate books separately from result export")
        return build_books()
    result, games = collect(args.ids)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "games.pgn").write_text("\n\n".join(games) + "\n", encoding="utf8")
    result["pgn_sha256"] = digest(OUT / "games.pgn")
    (OUT / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(f"Exported {len(args.ids)} matches and {len(games)} games to {OUT}")


if __name__ == "__main__":
    main()
