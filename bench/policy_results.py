"""Summarize explicit policy pilot IDs after running bench/audit.py on those IDs."""
import argparse
from collections import Counter, defaultdict
import json
import math
import random
import re

from conv_rating import RUNS, calibration, match, require
from openbench_local import ROOT, digest

OUT = RUNS / "policy"
MODEL = "JEPA-policy.nnue"
BASELINE = "million-baseline.nnue"
ENGINE = "jepa-policy.exe"
POLICIES = {"policy", "directpolicy"}


def verify_external(cfg, sha, files):
    name = cfg["base_engine"]
    candidates = [ROOT / "engine" / name, *(ROOT / ".rivals").glob("*/" + name)]
    exe = next((p for p in candidates if p.is_file() and digest(p) == sha["base"]), None)
    require(exe is not None and cfg["base_mode"] == "external", f"Unknown external engine {name}")
    files["base"] = exe
    if "base_bin" in sha:
        files["base_bin"] = exe.with_suffix(".bin")
    opts = cfg.get("base_config", {})
    for key, value in opts.items():
        if "base_" + key in sha:
            files["base_" + key] = exe.parent / value
    if name != "jepa.exe":
        return None
    # The external worker records the UCI Model option. Hash the referenced files
    # at export separately from match-time hashes if that worker did not record them.
    model = (exe.parent / opts["Model"]).resolve()
    require(model.parent == (ROOT / "models").resolve() and model.is_file(), "Missing external NNUE")
    paths = [model]
    for ext in ("pred", "add"):
        sidecar = model.with_suffix(".nnue." + ext)
        if sidecar.exists():
            paths.append(sidecar)
    if model.name == "JEPAfish-v1.nnue":
        require(len(paths) == 2 and all(digest(p) == digest(ROOT / "public/engine" / p.name)
                                        for p in paths), "External JEPAfish differs from publication")
    return {p.name: digest(p) for p in paths}


def verify(trial):
    cfg, sha = trial["config"], trial["sha256"]
    require(cfg["engine"] == ENGINE and not cfg.get("dev_engine"), "Expected the policy engine")
    book = ROOT / "bench" / cfg["book"]
    files = dict(engine=ROOT / "engine" / ENGINE, book=book)
    names = [line.partition("|")[0].strip() for line in book.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.startswith("#")]
    random.Random(cfg["seed"]).shuffle(names)
    require(names[:cfg["games"] // 2] == trial["openings"], "Opening schedule mismatch")
    external = None
    for side in ("dev", "base"):
        if cfg.get(side + "_engine"):
            external = verify_external(cfg, sha, files)
            continue
        name = cfg[side + "_model"]
        require(name in (MODEL, BASELINE), f"Unexpected evaluator {name}")
        model = files[side] = ROOT / "models" / name
        policy = model.with_suffix(".nnue.policy")
        require(not model.with_suffix(".nnue.pred").exists(), "Unexpected forecast sidecar")
        if name == MODEL:
            require(sha[side] == digest(ROOT / "public/engine/JEPAfish-v1.nnue")
                    == digest(ROOT / "models/JEPAfish-v1.nnue"), "JEPAfish evaluator changed")
            meta = json.loads(model.with_suffix(".json").read_bytes())
            require(meta["sha256"][policy.name] == sha.get(side + "_policy")
                    and policy.stat().st_size == 2 * 4 * meta["policy_floats"],
                    "Sidecar does not match the trained policy pair")
        if policy.exists() or name == MODEL or cfg[side + "_mode"] in POLICIES:
            files[side + "_policy"] = policy
    require(set(sha) == set(files), f"Manifest keys differ by {set(files) ^ set(sha)}")
    for key, path in files.items():
        require(path.is_file() and digest(path) == sha[key], f"Missing or changed {key} file {path.name}")
    sidecar_size = files["dev_policy"].stat().st_size if "dev_policy" in files else 0
    return dict(model=cfg["dev_model"], engine=ENGINE, engine_sha256=sha["engine"],
                model_sha256=sha["dev"], policy_sha256=sha.get("dev_policy"),
                model_bytes=files["dev"].stat().st_size, policy_bytes=sidecar_size,
                weights_bytes=files["dev"].stat().st_size + sidecar_size,
                executable_bytes=files["engine"].stat().st_size), external


def replays(trial, row):
    cfg = trial["config"]
    counts = {"dev": Counter(), "base": Counter()}
    reasons, games = Counter(), []
    for n in range(1, row["games"] + 1):
        path = RUNS / "replays" / f"{row['id']}-{n}.json"
        replay = json.loads(path.read_bytes())
        pgn = replay["pgn"].strip()
        headers = dict(re.findall(r'^\[(\w+) "(.*)"\]$', pgn, flags=re.M))
        require(headers["Round"] == str(n) and headers["SearchLimit"] == row["tc"],
                f"Wrong round or time control in {path.name}")
        reasons[headers["Termination"]] += 1
        games.append(pgn)
        for ply, frame in enumerate(replay["frames"][:-1]):
            entry = frame["engines"][ply % 2]
            if not entry:
                continue
            side = "dev" if ply % 2 == (n - 1) % 2 else "base"
            mode = cfg[side + "_mode"]
            require(entry["mode"] == mode, f"Wrong mode in {path.name} at ply {ply}")
            if mode == "external":
                continue
            require(len(entry["current"]) == 4 and "forecast" not in entry,
                    f"Unexpected readings in {path.name} at ply {ply}")
            calls, moves = entry.get("policyCalls", 0), entry.get("policyMoves", 0)
            require(type(calls) is int and type(moves) is int and min(calls, moves) >= 0,
                    "Invalid policy counters")
            if mode in POLICIES:
                require({"policyCalls", "policyMoves"} <= entry.keys(), "Missing policy counts")
            elif mode == "tuned":
                require(calls == moves == 0, "Tuned control called the policy")
            root = "policyFrom" in entry or "policyTo" in entry
            if root:
                require(mode in POLICIES and calls > 0 and math.isfinite(entry["policyFrom"])
                        and math.isfinite(entry["policyTo"]), "Invalid root policy logits")
            counts[side].update(dict(reports=1, calls=calls, moves=moves, active=int(calls > 0), root=int(root)))
    for side, c in counts.items():
        if cfg.get(side + "_engine"):
            continue
        stats = row["telemetry"][side]
        n = stats["moves"]
        require(n == c["reports"], "Missing search reports")
        stats.update(policy_calls=c["calls"], policy_moves=c["moves"], root_policy_searches=c["root"],
                     searches_using_policy=c["active"], policy_search_pct=round(100 * c["active"] / n, 3),
                     mean_policy_calls=round(c["calls"] / n, 3), mean_policy_moves=round(c["moves"] / n, 3),
                     moves_per_policy_call=round(c["moves"] / c["calls"], 3) if c["calls"] else None)
    row.update(terminations=dict(reasons), hashes=trial["sha256"], mode=cfg["dev_mode"], model=cfg["dev_model"],
               opponent_mode=cfg["base_mode"], opponent_model=cfg.get("base_model"),
               opponent_options=cfg.get("base_config", {}), book=cfg["book"], seed=cfg["seed"],
               jobs=cfg["jobs"], hash_mb=cfg["hash"], max_plies=cfg["max_plies"],
               no_adjudication=cfg["no_adjudication"])
    return games


def collect(ids):
    require(ids and len(set(ids)) == len(ids), "Supply distinct test IDs")
    candidates, ladders, rows, games = {}, defaultdict(list), [], []
    for test in ids:
        trial = json.loads((RUNS / f"match-{test}.json").read_bytes())
        who, external = verify(trial)
        name = who["model"]
        require(candidates.setdefault(name, who) == who, f"Weights changed for {name}")
        row = match(test, trial)
        require(row["telemetry"], f"Missing replays for #{test}")
        games.extend(replays(trial, row))
        if external:
            row["external_model_sha256_at_export"] = external
        rows.append(row)
        cfg, opts = trial["config"], row["opponent_options"]
        if (cfg.get("base_uci", {}).get("name") == "Stockfish 19"
                and opts.get("UCI_LimitStrength") is True and "UCI_Elo" in opts):
            key = (name, row["mode"], row["tc"], row["book"], row["jobs"], row["hash_mb"],
                   row["max_plies"], row["no_adjudication"])
            ladders[key].append(trial)
        a = row["telemetry"]["dev"]
        print(f"#{test} {row['mode']} vs {row['opponent']} {row['tc']} "
              f"{row['wins']}-{row['draws']}-{row['losses']} {row['score_pct']}% "
              f"Elo delta {row['elo_delta']} {row['paired_95']} "
              f"depth {a['mean_depth']} wall ms {a['mean_wall_ms']} calls/move {a['mean_policy_calls']}")
    fits = []
    for trials in ladders.values():
        fit = calibration(trials)
        cfg = trials[0]["config"]
        fit.update(mode=cfg["dev_mode"], model=cfg["dev_model"], tc=cfg["tc"], jobs=cfg["jobs"],
                   hash_mb=cfg["hash"], book=cfg["book"])
        print("Stockfish 19 local calibration", fit)
        fits.append(fit)
    return dict(candidates=list(candidates.values()), games=len(games), matches=rows, calibrations=fits,
                note="Match scores and Elo differences are candidate-relative. Policy counts are per searched "
                     "turn. Only limited Stockfish 19 levels enter each local calibration, grouped by "
                     "model, mode and test conditions. Confidence intervals retain opening pairs."), games


def main():
    global ENGINE, OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int)
    parser.add_argument("--focus", action="store_true")
    args = parser.parse_args()
    if args.focus:
        ENGINE = "jepa-focus.exe"
        OUT = RUNS / "focus"
    result, games = collect(args.ids)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "games.pgn").write_text("\n\n".join(games) + "\n", encoding="utf8")
    result["pgn_sha256"] = digest(OUT / "games.pgn")
    (OUT / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(f"Exported {len(result['matches'])} matches and {len(games)} games to {OUT}")


if __name__ == "__main__":
    main()
