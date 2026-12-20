"""Export completed scaling pilot IDs with paired OpenBench scores and move telemetry."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
OUT = RUNS / "scale"
POLICIES = {"policy", "directpolicy"}
MODELS = {
    "jepa-large.exe": {"large-jepa", "large-baseline", "large-free"},
    "jepa-712.exe": {"medium-free","medium-baseline"},
    "jepa.exe": {"small-jepa", "small-baseline", "million-baseline"},
    "jepa-focus.exe": {"policy32", "fold6", "JEPA-policy"},
    "jepa-delta.exe": {"delta6", "delta2"},
    "jepa-focus200.exe": {"policy200"},
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify(trial, root=ROOT):
    """Resolve nested models from the scale directory and check every worker digest."""
    cfg, hashes = trial["config"], trial["sha256"]
    tc = [f"{label}={cfg[k]}" for k, label in (("nodes","N"), ("depth","D"), ("movetime","MT"))
          if cfg.get(k)]
    require(tc == [cfg["tc"]] == [cfg["base_tc"]], "Expected matching search budgets")
    book = root / "bench" / cfg["book"]
    require(book.parent == root / "bench" and book.suffix == ".txt", "Invalid book")
    names = [line.partition("|")[0].strip() for line in book.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.startswith("#")]
    random.Random(cfg["seed"]).shuffle(names)
    require(names[:cfg["games"]//2] == trial["openings"], "Opening schedule differs from seeded book")
    files = {"book": book}
    players = {}
    directory = root / "models/scale"
    for side in ("dev", "base"):
        external = bool(cfg.get(side+"_engine"))
        binary = cfg[side+"_engine"] if external else cfg["engine"]
        require(binary in MODELS, f"Unexpected scaling engine {binary}")
        exe = files[side if external else "engine"] = root / "engine" / binary
        if external:
            opts = cfg[side+"_config"]
            require(cfg[side+"_mode"] == "external" and opts.get("Threads", 1) == 1
                    and opts["Hash"] == cfg["hash"], "Unexpected UCI configuration")
            net = (exe.parent / opts["Model"]).resolve()
            mode = opts["Mode"]
        else:
            # Internal Model arguments are absolute at launch, basenames in the manifest.
            name = cfg[side+"_model"]
            net = (directory.parent if name == "JEPA-policy.nnue" else directory) / name
            mode = cfg[side+"_mode"]
        parent = directory.parent if net.name in ("JEPA-policy.nnue","million-baseline.nnue") else directory
        require(net.parent == parent and net.suffix == ".nnue" and net.stem in MODELS[binary],
                f"Unexpected model for {binary}: {net}")
        width = {"jepa-focus.exe":32, "jepa-focus200.exe":200, "jepa-delta.exe":32}.get(binary, 0)
        single = binary == "jepa-delta.exe"
        require(not single or mode != "directpolicy", "Delta model has no second policy")
        require(mode == "tuned" or (width and mode in POLICIES), f"Unsupported mode {mode}")
        model_bytes = net.stat().st_size
        require(model_bytes == 4*{"jepa-large.exe":358881,"jepa-712.exe":280181}.get(binary,201481),
                f"Wrong weight count for {net.name}")
        assets = {net.name: digest(net)}
        if not external:
            files[side] = net
        else:
            for key in (side+"_Model", side+"_model"):
                if key in hashes:
                    files[key] = net
        policy_bytes = 0
        if width:
            policy = net.with_suffix(".nnue.policy")
            policy_bytes = policy.stat().st_size
            expected = 4*17832 if single else 8*(641*width + 128)
            require(policy_bytes == expected, f"Invalid policy size for {net.name}")
            assets[policy.name] = digest(policy)
            if not external:
                files[side+"_policy"] = policy
            else:
                for key in (side+"_policy", side+"_Model_policy", side+"_model_policy"):
                    if key in hashes:
                        files[key] = policy
        for suffix in ("pred", "add", "boost"):
            require(not net.with_suffix(".nnue."+suffix).exists(), f"Unexpected {suffix} for {net.name}")
        players[side] = dict(engine=binary, engine_sha256=digest(exe), external=external,
                             model=net.relative_to(root/"models").as_posix(), mode=mode,
                             model_bytes=model_bytes, executable_bytes=exe.stat().st_size,
                             policy_width=width, policy_bytes=policy_bytes,
                             active_parameters=model_bytes//4 + (policy_bytes//(4 if single else 8)
                                                               if mode in POLICIES else 0),
                             weights_bytes=model_bytes+policy_bytes, weights_sha256_at_export=assets)
    require(set(files) == set(hashes), f"Unexpected worker digest keys {set(files)^set(hashes)}")
    for key, path in files.items():
        require(digest(path) == hashes[key], f"Changed {key}: {path.name}")
    return players


def collect(ids):
    from conv_rating import match
    from policy_results import replays
    require(ids and len(set(ids)) == len(ids), "Supply distinct test IDs")
    rows, games = [], []
    for test in ids:
        trial = json.loads((RUNS/f"match-{test}.json").read_bytes())
        players = verify(trial)
        row = match(test, trial)
        require(row["telemetry"], f"No replays for #{test}")
        games.extend(replays(trial, row))
        row["players"] = players
        for side, prefix in (("dev", ""), ("base", "opponent_")):
            player, stats = players[side], row["telemetry"][side]
            for key in ("mode", "model"):
                row[prefix+key] = player[key]
            nodes, ms, wall = [sum(p[side+"_"+k] for p in trial["pairs"])
                               for k in ("nodes","uci_ms","wall_ns")]
            n = stats["moves"]
            require(stats["depth_samples"] == n and stats["mean_nodes"] == round(nodes/n, 3)
                    and stats["mean_uci_ms"] == round(ms/n, 3) and wall > 0, "Missing search telemetry")
            if player["mode"] in POLICIES and not player["external"]:
                require(stats["policy_calls"] > 0, f"Policy inactive for {side} in #{test}")
            stats.update(total_nodes=nodes, total_uci_ms=ms, total_wall_ms=round(wall/1e6, 3),
                         wall_nps=round(nodes*1e9/wall), uci_nps=round(nodes*1000/ms) if ms else None)
        rows.append(row)
        print(f"#{test} {row['candidate']} vs {row['opponent']} {row['tc']} "
              f"{row['wins']}-{row['draws']}-{row['losses']} {row['score_pct']}% "
              f"Elo difference {row['elo_delta']} {row['paired_95']}")
        for side, a in row["telemetry"].items():
            print(f"  {side} depth {a['mean_depth']} wall ms {a['mean_wall_ms']} "
                  f"UCI ms {a['mean_uci_ms']} nodes {a['mean_nodes']} wall NPS {a['wall_nps']} "
                  f"policy calls {a.get('mean_policy_calls')}")
    return dict(games=len(games), matches=rows,
                note="Elo differences are candidate-relative at the stated budget. Wall time includes UCI "
                     "round trips. Search time is UCI elapsed time, not process CPU time. External UCI players "
                     "lack policy counters. Active parameters count evaluator plus one selected policy. "
                     "Each delta file holds one policy and other policy files hold two. Worker hashes differ in scope from export-time "
                     "weight digests."), games


def csv_row(row):
    result = {k:row[k] for k in ("id", "candidate", "opponent", "tc", "games", "wins", "draws", "losses",
                                  "score_pct", "elo_delta", "book", "seed", "jobs", "hash_mb")}
    result["delta_low_95"], result["delta_high_95"] = row["paired_95"] or [None, None]
    for side, prefix in (("dev","candidate_"), ("base","opponent_")):
        for key in ("engine", "model", "mode", "active_parameters", "policy_width", "model_bytes",
                    "policy_bytes", "weights_bytes", "executable_bytes"):
            result[prefix+key] = row["players"][side][key]
        for key in ("moves", "mean_depth", "mean_wall_ms", "mean_uci_ms", "mean_nodes", "total_nodes",
                    "total_wall_ms", "total_uci_ms", "wall_nps", "uci_nps", "policy_search_pct",
                    "mean_policy_calls", "mean_policy_moves"):
            result[prefix+key] = row["telemetry"][side].get(key)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int)
    result, games = collect(parser.parse_args().ids)
    export(result,games)


def export(result,games):
    require(result["games"]==len(games)==sum(t["games"] for t in result["matches"]), "Partial export")
    require(len(set(t["id"] for t in result["matches"]))==len(result["matches"]), "Repeated matches")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/"games.pgn").write_text("\n\n".join(games)+"\n", encoding="utf8")
    result["pgn_sha256"] = digest(OUT/"games.pgn")
    (OUT/"results.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
    rows = [csv_row(row) for row in result["matches"]]
    with (OUT/"results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} matches and {len(games)} games to {OUT}")


if __name__ == "__main__":
    main()
