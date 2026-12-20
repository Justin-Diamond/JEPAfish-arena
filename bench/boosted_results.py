"""Export the JEPA Boosted pilot. Run bench/audit.py on the same IDs first."""
import argparse
from collections import Counter
import csv
import io
import json
import math
import sys

import chess.pgn

from conv_rating import RUNS, match, require
from openbench_local import ROOT, digest

sys.path.insert(0, str(ROOT / "training"))
from prepare import encode

OUT = RUNS / "boosted"
MODEL = "JEPA-Boosted.nnue"
NAMES = ("material", "space", "activity", "king_safety")
SCALES = (40, 100, 100, 100)


def verify_files(trial):
    cfg, sha = trial["config"], trial["sha256"]
    require(cfg["engine"] == "JEPA-Boosted.exe" and not cfg.get("dev_engine")
            and cfg["dev_model"] == MODEL and cfg["dev_mode"] == "boosted",
            "Expected the JEPA Boosted candidate")
    model = ROOT / "models" / MODEL
    files = dict(engine=ROOT / "engine" / cfg["engine"], book=ROOT / "bench" / cfg["book"],
                 dev=model, dev_boost=model.with_suffix(".nnue.boost"))
    require(sha["dev"] == digest(model.with_name("baseline.nnue")), "Base NNUE differs from baseline")
    if cfg.get("base_engine"):
        name = cfg["base_engine"]
        candidates = [ROOT / "engine" / name, *(ROOT / ".rivals").glob("*/" + name)]
        exe = next((p for p in candidates if p.is_file() and digest(p) == sha["base"]), None)
        require(exe is not None and cfg["base_mode"] == "external", f"Unknown external engine {name}")
        files["base"] = exe
        if "base_bin" in sha:
            files["base_bin"] = exe.with_suffix(".bin")
        options = dict(cfg.get("base_config", {}))
        if cfg.get("base_uci", {}).get("name") == "JEPAfish Conv":
            options.setdefault("EvalFile", "jepa-conv.jpc")
        for key, value in options.items():
            if "base_" + key in sha:
                files["base_" + key] = exe.parent / value
    else:
        require(cfg["base_model"] == MODEL and cfg["base_mode"] in ("tuned", "present"),
                "Expected a matched control")
        files.update(base=model, base_boost=files["dev_boost"])
    require(set(files) == set(sha), f"Manifest keys differ by {set(files) ^ set(sha)}")
    for key, file in files.items():
        require(file.is_file() and digest(file) == sha[key], f"Missing or changed {key} file {file.name}")
    return dict(model=MODEL, mode="boosted", engine=cfg["engine"], hash_mb=cfg["hash"],
                model_sha256=sha["dev"], boost_sha256=sha["dev_boost"], engine_sha256=sha["engine"],
                model_bytes=model.stat().st_size, boost_bytes=files["dev_boost"].stat().st_size,
                executable_bytes=files["engine"].stat().st_size)


def check_report(e, board, count):
    mode = e["mode"]
    labels = ["current", "deterministic"]
    if mode == "boosted":
        require(e["horizon"] == 6 and "gapTermsCp" in e, "Missing six-ply forecast terms")
        labels.append("forecast")
    else:
        require(not {"forecast", "horizon", "gapTermsCp"} & e.keys(), "Forecast leaked into a control")
    for key in labels:
        require(len(e[key]) == 4 and all(len(pair) == 2 and all(map(math.isfinite, pair))
                                        for pair in e[key]), f"Invalid {key} readings")
    # Independent reconstruction on each side's first report and every 13th thereafter.
    if board is not None:
        _, expected = encode(board)
        for k, scale in enumerate(SCALES):
            for color in (0, 1):
                require(abs(e["deterministic"][k][color] - scale * expected[2*k + color]) < .001,
                        f"Wrong deterministic {NAMES[k]} at {board.fen()}")
        count["samples"] += 1
    base, rules, corr, total = (e[k] for k in ("baseCp", "rulesCp", "correctionCp", "staticCp"))
    require(all(type(v) is int for v in (base, rules, corr, total)) and abs(corr) <= 100
            and total == math.trunc((base + rules + corr) / 2), "Invalid static evaluation")
    require(type(e["corrections"]) is int and e["corrections"] >= 0, "Invalid search count")
    require(mode != "tuned" or (corr == 0 and e["corrections"] == 0), "Tuned control applied a correction")
    count["search"] += e["corrections"]
    if "gapTermsCp" in e:
        terms = e["gapTermsCp"]
        require(len(terms) == 4 and all(map(math.isfinite, terms))
                and abs(min(100, max(-100, sum(terms))) - corr) <= .51,
                "Gap terms do not explain correction")
        count["terms"] += 1
        for name, term in zip(NAMES, terms):
            count[name] += abs(term)
    change = total - math.trunc((base + rules) / 2)
    count["moves"] += 1
    count["nonzero"] += corr != 0
    count["absolute"] += abs(corr)
    count["changed"] += change != 0
    count["static"] += abs(change)


def inspect(trial, row):
    cfg = trial["config"]
    counts = {"dev": Counter(), "base": Counter()}
    reasons, games = Counter(), []
    for n in range(1, row["games"] + 1):
        path = RUNS / "replays" / f"{row['id']}-{n}.json"
        replay = json.loads(path.read_bytes())
        pgn = replay["pgn"].strip()
        game = chess.pgn.read_game(io.StringIO(pgn))
        require(game and not game.errors and game.headers["Round"] == str(n)
                and game.headers["SearchLimit"] == row["tc"], f"Invalid PGN in {path.name}")
        reasons[game.headers["Termination"]] += 1
        games.append(pgn)
        moves = list(game.mainline_moves())
        require(len(moves) + 1 == len(replay["frames"]), "Move count mismatch")
        board = game.board()
        per_game = Counter()
        for ply, move in enumerate(moves):
            side = "dev" if ply % 2 == (n - 1) % 2 else "base"
            entry = replay["frames"][ply]["engines"][ply % 2]
            if entry:
                require(entry["mode"] == cfg[side + "_mode"], "Replay mode mismatch")
                if entry["mode"] != "external":
                    check_report(entry, board if per_game[side] % 13 == 0 else None, counts[side])
                    per_game[side] += 1
            board.push(move)
    row.update(terminations=dict(reasons), hashes=trial["sha256"], opponent_mode=cfg["base_mode"],
               opponent_options=cfg.get("base_config", {}), book=cfg["book"], seed=cfg["seed"],
               jobs=cfg["jobs"], max_plies=cfg["max_plies"], no_adjudication=cfg["no_adjudication"])
    for side, c in counts.items():
        if cfg.get(side + "_engine"):
            continue
        stats = row["telemetry"][side]
        n = stats["moves"]
        require(n == c["moves"] and c["samples"] and c["terms"] in (0, n), "Incomplete telemetry")
        stats.update(deterministic_samples=c["samples"], nonzero_corrections=c["nonzero"],
                     search_correction_calls=c["search"], mean_search_correction_calls=round(c["search"] / n, 3),
                     nonzero_correction_pct=round(c["nonzero"] * 100 / n, 3),
                     mean_abs_correction_cp=round(c["absolute"] / n, 4),
                     changed_static_pct=round(c["changed"] * 100 / n, 3),
                     mean_abs_static_change_cp=round(c["static"] / n, 4))
        if c["terms"]:
            stats["mean_abs_gap_terms_cp"] = {k: round(c[k] / n, 4) for k in NAMES}
    return games


def csv_row(row):
    record = {k: row[k] for k in ("id", "candidate", "opponent", "opponent_mode", "tc", "games",
                                    "wins", "draws", "losses", "score_pct", "elo_delta")}
    record["delta_low_95"], record["delta_high_95"] = row["paired_95"] or [None, None]
    for side, prefix in (("dev", "candidate_"), ("base", "opponent_")):
        stats = row["telemetry"][side]
        for key in ("moves", "mean_depth", "mean_wall_ms", "mean_uci_ms", "mean_nodes",
                    "deterministic_samples", "search_correction_calls", "mean_search_correction_calls",
                    "nonzero_corrections", "nonzero_correction_pct",
                    "mean_abs_correction_cp", "changed_static_pct", "mean_abs_static_change_cp"):
            record[prefix + key] = stats.get(key)
        for k in NAMES:
            record[prefix + "mean_abs_" + k + "_cp"] = stats.get("mean_abs_gap_terms_cp", {}).get(k)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", type=int, nargs="+")
    ids = parser.parse_args().ids
    require(len(ids) == len(set(ids)), "Duplicate test IDs")
    rows, games, candidate = [], [], None
    for test in ids:
        trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
        identity = verify_files(trial)
        require(candidate is None or candidate == identity, "Candidate changed between matches")
        candidate = identity
        row = match(test, trial)
        require(row["telemetry"], f"Missing replays for test {test}")
        games.extend(inspect(trial, row))
        rows.append(row)
        a = row["telemetry"]["dev"]
        print(f"#{test} vs {row['opponent']} {row['tc']} {row['wins']}-{row['draws']}-{row['losses']} "
              f"{row['score_pct']}% Elo delta {row['elo_delta']} {row['paired_95']} "
              f"depth {a['mean_depth']} wall ms {a['mean_wall_ms']} "
              f"nonzero {a['nonzero_correction_pct']}% mean absolute {a['mean_abs_correction_cp']} cp")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "games.pgn").write_text("\n\n".join(games) + "\n", encoding="utf8")
    result = dict(candidate=candidate, games=len(games), matches=rows, pgn_sha256=digest(OUT / "games.pgn"),
                  note="Each Elo difference is relative to the opponent. Corrections describe the current "
                       "board. Search correction calls count evaluations in the tree. Concept magnitudes "
                       "precede clipping and blending. Static change "
                       "compares the blended score with and without the correction on the same board. "
                       "A changed score need not affect the chosen move.")
    (OUT / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    records = [csv_row(row) for row in rows]
    with (OUT / "results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(f"Exported {len(rows)} matches and {len(games)} games to {OUT}")


if __name__ == "__main__":
    main()
