"""Export audited wide convolutional OpenBench trials. Pass explicit completed IDs."""
import argparse
from collections import Counter
import csv
import json
import random
import re

from conv_rating import RUNS, match, require
from openbench_local import ROOT, digest

OUT = RUNS / "wide"
ENGINE = "jepa-wide.exe"
WEIGHTS = tuple("conv-wide/"+model+".jpc" for model in ("jepa", "extra", "capacity", "direct", "named"))
CONV_MODES = {"conv", "blended"}


def verify(trial):
    cfg, hashes = trial["config"], trial["sha256"]
    require(cfg.get("engine") is None and cfg["dev_engine"] == ENGINE, "Expected two external engines")
    tc = f"MT={cfg['movetime']}" if cfg.get("movetime") else f"N={cfg['nodes']}"
    require(bool(cfg.get("movetime")) != bool(cfg.get("nodes")) and cfg["tc"] == tc,
            "Expected a fixed move time or node limit")
    book = ROOT / "bench" / cfg["book"]
    names = [line.partition("|")[0].strip() for line in book.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.startswith("#")]
    random.Random(cfg["seed"]).shuffle(names)
    require(names[:cfg["games"] // 2] == trial["openings"], "Opening schedule differs from the seeded book")
    files = {"book": book}
    players = {}
    for side in ("dev", "base"):
        exe = files[side] = ROOT / "engine" / cfg[side + "_engine"]
        opts = cfg[side + "_config"]
        require(cfg[side + "_mode"] == "external" and opts["Threads"] == 1 and opts["Hash"] == cfg["hash"],
                "Unexpected worker settings")
        assets = {}
        if exe.name in (ENGINE, "jepa-conv.exe"):
            mode = opts.get("Mode", "conv")
            require(mode in CONV_MODES, "Unexpected convolutional mode")
            net = files[side + "_EvalFile"] = (exe.parent / opts["EvalFile"]).resolve()
            if side == "dev":
                require(net.relative_to(ROOT / "models").as_posix() in WEIGHTS, "Expected wide CNN weights")
            elif exe.name == ENGINE:
                require(net.parent == ROOT / "models/conv-wide" and net.suffix == ".jpc",
                        "Expected wide control weights")
            else:
                require(net.parent == ROOT / "models/conv-pilot" and net.suffix == ".jpc",
                        "Expected pilot control weights")
        else:
            require(exe.name in ("jepa.exe", "JEPA-first.exe"), f"Unknown control {exe.name}")
            mode = opts.get("Mode", "foresight" if exe.name == "JEPA-first.exe" else "plain")
            net = (exe.parent / opts.get("Model", "../models/JEPA-first.nnue")).resolve()
            require(net.parent == ROOT / "models" and net.suffix == ".nnue" and
                    ((exe.name == "JEPA-first.exe" and net.name == "JEPA-first.nnue")
                     or (exe.name == "jepa.exe" and "Model" in opts)), "Invalid NNUE control")
            # External UCI Model files were not hashed by older workers. Keep these
            # observations separate from the immutable match-time manifest.
            for key in (side + "_Model", side + "_model"):
                if key in hashes:
                    files[key] = net
            pred = net.with_suffix(".nnue.pred")
            require(mode != "foresight" or pred.is_file(), "Missing forecast weights")
            if pred.is_file():
                assets[pred.name] = digest(pred)
                for key in (side + "_pred", side + "_Model_pred"):
                    if key in hashes:
                        files[key] = pred
        assets[net.name] = digest(net)
        players[side] = dict(engine=exe.name, mode=mode, options=opts, engine_sha256=hashes[side],
                             model=net.relative_to(ROOT / "models").as_posix(), model_bytes=net.stat().st_size,
                             weights_bytes=sum((net.parent / name).stat().st_size for name in assets),
                             executable_bytes=exe.stat().st_size, weights_sha256_at_export=assets)
    require(set(files) == set(hashes), f"Unexpected manifest keys {set(files) ^ set(hashes)}")
    for key, path in files.items():
        require(path.is_file() and digest(path) == hashes[key], f"Missing or changed {key} file {path.name}")
    return players


def replays(trial, row):
    totals = {"dev": Counter(), "base": Counter()}
    reasons, games = Counter(), []
    for n in range(1, row["games"] + 1):
        path = RUNS / "replays" / f"{row['id']}-{n}.json"
        replay = json.loads(path.read_bytes())
        pgn = replay["pgn"].strip()
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', pgn, flags=re.M))
        require(headers["Round"] == str(n) and headers["SearchLimit"] == row["tc"],
                f"Wrong round or search budget in {path.name}")
        games.append(pgn)
        reasons[headers["Termination"]] += 1
        if n % 2:
            pair = {"dev": Counter(), "base": Counter()}
        for ply, frame in enumerate(replay["frames"][:-1]):
            entry = frame["engines"][ply % 2]
            if not entry:
                continue
            side = "dev" if ply % 2 == (n - 1) % 2 else "base"
            require(entry["mode"] == "external" and all(type(entry.get(k)) is int and entry[k] >= 0
                    for k in ("depth", "nodes", "timeMs")), f"Missing search data in {path.name}, ply {ply}")
            pair[side].update(dict(moves=1, nodes=entry["nodes"], uci_ms=entry["timeMs"]))
        if n % 2 == 0:
            observed = trial["pairs"][n // 2 - 1]
            for side, c in pair.items():
                require(all(c[k] == observed[side + "_" + k] for k in ("nodes", "uci_ms")),
                        f"Replay totals differ for {side} in #{row['id']} pair {n // 2}")
                totals[side].update(c)
                totals[side]["wall_ns"] += observed[side + "_wall_ns"]
    for side, c in totals.items():
        stats = row["telemetry"][side]
        require(c["moves"] == stats["moves"] == stats["depth_samples"] and c["wall_ns"] > 0,
                "Incomplete timing or depth telemetry")
        stats.update(total_nodes=c["nodes"], total_uci_ms=c["uci_ms"],
                     total_wall_ms=round(c["wall_ns"] / 1e6, 3),
                     wall_nps=round(c["nodes"] * 1e9 / c["wall_ns"]),
                     uci_nps=round(c["nodes"] * 1000 / c["uci_ms"]) if c["uci_ms"] else None)
    row["terminations"] = dict(reasons)
    return games


def csv_row(row):
    result = {k: row[k] for k in ("id", "candidate", "opponent", "tc", "games", "wins", "draws", "losses",
                                    "score_pct", "elo_delta", "book", "seed", "jobs", "hash_mb")}
    result["delta_low_95"], result["delta_high_95"] = row["paired_95"] or [None, None]
    for side, prefix in (("dev", "candidate_"), ("base", "opponent_")):
        for key in ("engine", "model", "mode", "model_bytes", "weights_bytes", "executable_bytes"):
            result[prefix + key] = row["players"][side][key]
        for key in ("moves", "mean_depth", "mean_wall_ms", "mean_uci_ms", "mean_nodes", "total_nodes",
                    "total_wall_ms", "total_uci_ms", "wall_nps", "uci_nps"):
            result[prefix + key] = row["telemetry"][side][key]
    return result


def collect(ids):
    require(ids and len(ids) == len(set(ids)), "Supply distinct test IDs")
    rows, games = [], []
    for test in ids:
        trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
        players = verify(trial)
        row = match(test, trial)
        require(row["telemetry"], f"Missing replays for #{test}")
        cfg = trial["config"]
        row.update(players=players, mode=players["dev"]["mode"], opponent_mode=players["base"]["mode"],
                   hashes=trial["sha256"], hash_mb=cfg["hash"], book=cfg["book"], seed=cfg["seed"],
                   jobs=cfg["jobs"], no_adjudication=cfg["no_adjudication"], max_plies=cfg["max_plies"])
        games.extend(replays(trial, row))
        rows.append(row)
        print(f"#{test} {row['mode']} vs {row['opponent']} {row['tc']} "
              f"{row['wins']}-{row['draws']}-{row['losses']} {row['score_pct']}% "
              f"Elo difference {row['elo_delta']} {row['paired_95']}")
        for side, a in row["telemetry"].items():
            print(f"  {side} depth {a['mean_depth']} wall ms {a['mean_wall_ms']} "
                  f"UCI ms {a['mean_uci_ms']} nodes {a['mean_nodes']} wall NPS {a['wall_nps']}")
    return dict(engine=ENGINE, models=sorted({r["players"]["dev"]["model"] for r in rows}), games=len(games), matches=rows,
                note="Each Elo difference is candidate-relative at its own budget. MT requests milliseconds "
                     "per move and N limits nodes. Wall time includes UCI round trips. Engine-reported UCI "
                     "time measures elapsed search time. Process CPU time was not recorded. Hashes are from "
                     "the worker. Export-time weight digests also cover external NNUE Model files."), games


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int)
    result, games = collect(parser.parse_args().ids)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "games.pgn").write_text("\n\n".join(games) + "\n", encoding="utf8")
    result["pgn_sha256"] = digest(OUT / "games.pgn")
    (OUT / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    rows = [csv_row(row) for row in result["matches"]]
    with (OUT / "results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} matches and {len(games)} games to {OUT}")


if __name__ == "__main__":
    main()
