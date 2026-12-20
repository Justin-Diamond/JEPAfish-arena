"""Export one JEPA-first OpenBench pilot after running bench/audit.py on the same IDs."""
import argparse
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from conv_rating import RUNS, calibration, match, require
from openbench_local import ROOT, digest

OUT = RUNS / "first"
MODEL = "JEPA-first.nnue"
CONCEPTS = ("material", "space", "activity", "king_safety")


def verify_files(trial):
    """Bind each result to the actual evaluator, predictor, engine, book and opponent."""
    c, hashes = trial["config"], trial["sha256"]
    require(c["dev_model"] == MODEL and c["dev_mode"] == "foresight", "Not a JEPA-first forecast test")
    files = {"engine": ROOT / "engine" / c["engine"], "book": ROOT / "bench" / c["book"]}
    for side in ("dev", "base"):
        if c.get(side + "_engine"):
            name = c[side + "_engine"]
            paths = [ROOT / "engine" / name, *sorted((ROOT / ".rivals").glob("*/" + name))]
            exe = next((p for p in paths if p.is_file() and digest(p) == hashes[side]), None)
            require(exe is not None, f"Missing or changed external player {name}")
            files[side] = exe
            if side + "_bin" in hashes:
                files[side + "_bin"] = exe.with_suffix(".bin")
            options = dict(c.get(side + "_config", {}))
            if c.get(side + "_uci", {}).get("name") == "JEPAfish Conv":
                options.setdefault("EvalFile", "jepa-conv.jpc")
            for key, value in options.items():
                if side + "_" + key in hashes:
                    files[side + "_" + key] = exe.parent / value
        else:
            files[side] = ROOT / "models" / c[side + "_model"]
            for suffix in ("add", "pred"):
                path = Path(str(files[side]) + "." + suffix)
                if path.is_file():
                    files[side + "_" + suffix] = path
    require("dev_pred" in hashes and "dev_add" not in hashes, "Unexpected predictor or additive model")
    require(set(files) == set(hashes), f"Unexpected manifest keys {set(files) ^ set(hashes)}")
    for key, path in files.items():
        require(path.is_file() and digest(path) == hashes[key], f"Changed {key} file {path.name}")
    return dict(model=MODEL, engine=c["engine"], mode=c["dev_mode"], hash_mb=c["hash"],
                engine_sha256=hashes["engine"], model_sha256=hashes["dev"],
                predictor_sha256=hashes["dev_pred"], weights_bytes=files["dev"].stat().st_size
                + files["dev_pred"].stat().st_size, executable_bytes=files["engine"].stat().st_size)


def replay_details(trial, row):
    """PGN order is opening, then color. Count each move's search exactly once."""
    cfg = trial["config"]
    counts = {s: Counter() for s in ("dev", "base")}
    reasons = Counter()
    pgns = []
    for n in range(1, row["games"] + 1):
        replay = json.loads((RUNS / "replays" / f"{row['id']}-{n}.json").read_bytes())
        pgn = replay["pgn"].strip()
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', pgn, flags=re.M))
        require(headers["Round"] == str(n) and headers["SearchLimit"] == row["tc"],
                f"Unexpected round or time control in #{row['id']}/{n}")
        reasons[headers["Termination"]] += 1
        pgns.append(pgn)
        for ply, frame in enumerate(replay["frames"][:-1]):
            e = frame["engines"][ply % 2]
            if not e:
                continue
            side = "dev" if ply % 2 == (n - 1) % 2 else "base"
            require(e["mode"] == cfg[side + "_mode"], "Replay player mode mismatch")
            if cfg[side + "_model"] != MODEL:
                continue
            c = counts[side]
            h = e["horizon"]
            chosen = e["chosen"]
            require(h in (4, 6, 8) and h == chosen["horizon"] and chosen["originPly"] == 1,
                    "Bad forecast origin or horizon")
            require(not {"blendCp", "breakdown", "staticCp"} & e.keys(), "Unexpected static rule blend")
            for source in (e, chosen):
                for label in ("current", "forecast"):
                    terms = source[label + "TermsCp"]
                    require(len(source[label]) == len(terms) == 4
                            and abs(sum(terms) - source[label + "Cp"]) <= .52,
                            "Concept contributions disagree with reported evaluation")
            for i, name in enumerate(CONCEPTS):
                c[name] += abs(chosen["forecastTermsCp"][i] - chosen["currentTermsCp"][i])
            c["moves"] += 1
            c[h] += 1
            c["predictions"] += e["predictions"]
            if e["mode"] == "foresight":
                bias = e["forecastBiasCp"]
                require(abs(bias) <= 16 and e["predictions"] > 0, "Bad forecast adjustment")
                require(e["forecastDeltaCp"] == chosen["forecastCp"] - chosen["currentCp"],
                        "Search forecast is inconsistent with the chosen move's evaluation")
                c["nonzero"] += bias != 0
                c["absolute"] += abs(bias)
                c["delta"] += abs(e["forecastDeltaCp"])
            elif e["mode"] == "tuned":
                require(e["predictions"] == 0 and not e.get("forecastBiasCp"), "Control used forecasts")
    row["terminations"] = dict(reasons)
    row["hashes"] = trial["sha256"]
    row["opponent_mode"] = cfg["base_mode"]
    row["opponent_options"] = cfg.get("base_config", {})
    row["book"] = cfg["book"]
    row["seed"] = cfg["seed"]
    row["jobs"] = cfg["jobs"]
    for side, c in counts.items():
        if not c:
            continue
        stats = row["telemetry"][side]
        total = stats["moves"]
        require(total == c["moves"], "Move count mismatch")
        stats.update(horizons={str(h): c[h] for h in (4, 6, 8)},
                     mean_horizon=round(sum(h * c[h] for h in (4, 6, 8)) / total, 4),
                     forecasts=c["predictions"], mean_forecasts=round(c["predictions"] / total, 3),
                     nonzero_bias_moves=c["nonzero"], nonzero_bias_pct=round(c["nonzero"] * 100 / total, 3),
                     mean_abs_bias_cp=round(c["absolute"] / total, 4),
                     chosen_mean_abs_forecast_change_cp={k: round(c[k] / total, 4) for k in CONCEPTS},
                     mean_abs_delta_cp=round(c["delta"] / total, 4) if c["predictions"] else None)
    return pgns


def csv_row(row):
    fields = {k: row[k] for k in ("id", "candidate", "opponent", "opponent_mode", "tc", "games", "wins",
                                   "draws", "losses", "score_pct", "elo_delta")}
    fields["delta_low_95"], fields["delta_high_95"] = row["paired_95"] or [None, None]
    for side, prefix in (("dev", "candidate"), ("base", "opponent")):
        stats = row["telemetry"][side]
        for k in ("moves", "mean_depth", "mean_wall_ms", "mean_uci_ms", "mean_nodes",
                  "mean_horizon", "mean_forecasts", "nonzero_bias_pct", "mean_abs_bias_cp"):
            fields[prefix + "_" + k] = stats.get(k)
    return fields


def collect(ids):
    require(ids and len(set(ids)) == len(ids), "Need distinct OpenBench test IDs")
    records, ladders, games = [], defaultdict(list), []
    identity = None
    for test in ids:
        trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
        who = verify_files(trial)
        require(identity is None or who == identity, "Candidate changed between matches")
        identity = who
        row = match(test, trial)
        require(row["telemetry"], f"Missing replays for test {test}")
        games.extend(replay_details(trial, row))
        records.append(row)
        cfg = trial["config"]
        opt = cfg.get("base_config", {})
        if (cfg.get("base_uci", {}).get("name") == "Stockfish 19" and
                opt.get("UCI_LimitStrength") is True and "UCI_Elo" in opt):
            ladders[cfg["tc"]].append(trial)
        a = row["telemetry"]["dev"]
        print(f"#{test} {row['opponent']} {row['tc']} {row['wins']}-{row['draws']}-{row['losses']} "
              f"{row['score_pct']}%  Elo difference {row['elo_delta']} {row['paired_95']} "
              f"depth {a['mean_depth']}  ms {a['mean_wall_ms']}  forecast {a['mean_forecasts']} "
              f"nonzero {a['nonzero_bias_pct']}%")
    fits = {tc: calibration(ts) for tc, ts in ladders.items()}
    for tc, result in fits.items():
        print(f"Stockfish 19 local scale {tc} {result}")
    result = dict(candidate=identity, games=len(games), matches=records, calibration=fits,
                  note="Each delta is relative to the named opponent. Calibration is local to these "
                       "Stockfish settings and conditions. A nonzero bonus need not change a move. "
                       "Forecast counts exclude display-only predictions.")
    return result, games


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int)
    args = parser.parse_args()
    result, games = collect(args.ids)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "games.pgn").write_text("\n\n".join(games) + "\n", encoding="utf8")
    result["pgn_sha256"] = digest(OUT / "games.pgn")
    (OUT / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    rows = [csv_row(r) for r in result["matches"]]
    with (OUT / "results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} matches, {len(games)} PGNs to {OUT}")


if __name__ == "__main__":
    main()
