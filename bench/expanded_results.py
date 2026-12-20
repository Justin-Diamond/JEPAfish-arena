"""Build the two-engine OpenBench report from the larger training run.

Run without options for a preview under runs/expanded-results/. Only completed
tests are shown. --final requires all 39 tests and their audits and also builds
the archive. Use --out-dir . only when replacing the public snapshot.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from acpl import hash_file, metrics
from championship import BOOK, CANDIDATE, FIELD, GPT, LADDER, OPTIONS, ROOT
from compile_championship import (
    RELEASE,
    REPS,
    RUNS,
    engine_row,
    local_ratings,
    match_row,
    mb,
    read,
    rnd,
    specs,
    sweep_bound,
    telemetry,
)
from expanded import CONTROL as BENCHMARK
from expanded import OUT as JUDGE
from expanded import PLAYERS, STUDY, matches
from publish_championship import published
from standings import render

MODELS = {name: (model + ".nnue", mode) for name, (model, mode) in PLAYERS.items()}
DIRECT_BOOK = "retest100.txt"
PREVIEW = RUNS / (STUDY + "-results")
COMMON = RUNS / (STUDY + "-common.json")
MEMORY = RUNS / (STUDY + "-memory.json")
DIRECT = (RELEASE, BENCHMARK)
EXPECTED = {(dev, name) for dev in MODELS for name in (*FIELD, *LADDER)} | {DIRECT}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def completed():
    """Ignore older releases, unrelated trials, failed tests and live manifests."""
    trials = {}
    for test, trial in matches():
        cfg, res = trial["config"], trial["results"]
        dev, name = cfg["dev_label"], cfg["base_label"]
        key = dev, name
        if (
            key not in EXPECTED
            or cfg["dev_mode"] != MODELS[dev][1]
            or cfg["book"] != (DIRECT_BOOK if key == DIRECT else BOOK)
            or cfg["games"] != 100
        ):
            continue
        check(key not in trials, f"Duplicate expanded tests for {key}")
        check((res["dev"], res["base"]) == key, f"Labels changed in #{test}")
        trials[key] = trial
    return trials


def validate(trials, final):
    """Check the experimental controls and pair outcomes before fitting ratings."""
    if final:
        check(
            trials.keys() == EXPECTED,
            f"Missing matches: {sorted(EXPECTED - trials.keys())}",
        )
    hashes = {}
    file_hash = lru_cache(maxsize=None)(hash_file)
    for (dev, name), t in trials.items():
        cfg, res, sha = t["config"], t["results"], t["sha256"]
        test = res["id"]
        check(
            cfg["base_tc"] == res["tc"] == "MT=20"
            and cfg["movetime"] == 20
            and cfg["max_plies"] == 300
            and cfg["no_adjudication"]
            and cfg["hash"] == 16,
            f"Unexpected search settings in #{test}",
        )
        check(
            sha["book"] == file_hash(ROOT / "bench" / cfg["book"]),
            f"Book changed in #{test}",
        )
        check(
            sha["engine"] == file_hash(ROOT / "engine" / cfg["engine"]),
            f"Engine changed in #{test}",
        )
        for side, player in (("dev", dev), ("base", name)):
            if player in MODELS:
                model, mode = MODELS[player]
                check(
                    (cfg[side + "_model"], cfg[side + "_mode"]) == (model, mode),
                    f"Unexpected model or mode in #{test}",
                )
                wanted = {side: file_hash(ROOT / "models" / model)}
                if player == RELEASE:
                    wanted[side + "_pred"] = file_hash(ROOT / "models" / (model + ".pred"))
                actual = {k: v for k, v in sha.items() if k.startswith(side)}
                check(actual == wanted, f"Weight mismatch for {player} in #{test}")
                ident = {
                    "engine": sha["engine"],
                    **{model + (".pred" if k.endswith("_pred") else ""): v for k, v in wanted.items()},
                }
            else:
                engine = "Stockfish 19" if player in LADDER else player
                options = (
                    ["UCI_LimitStrength=true", f"UCI_Elo={LADDER[player]}"]
                    if player in LADDER
                    else OPTIONS.get(player, [])
                )
                check(
                    cfg["base_mode"] == "external"
                    and cfg["base_option"] == options
                    and cfg["base_engine"] == Path(FIELD[engine]).name,
                    f"Unexpected opponent settings in #{test}",
                )
                ident = {k: v for k, v in sha.items() if k.startswith("base")}
                player = engine
            check(
                hashes.setdefault(player, ident) == ident,
                f"{player} changed in #{test}",
            )
        pairs = t["pairs"]
        check(
            len(set(t["openings"])) == len(pairs) == 50
            and [p["opening"] for p in pairs] == t["openings"],
            f"Invalid pairs in #{test}",
        )
        scores = Counter(v for p in pairs for v in p["dev_points"])
        check(
            all(len(p["dev_points"]) == 2 for p in pairs)
            and [scores[x] for x in (1, 0.5, 0)] == [res["wins"], res["draws"], res["losses"]]
            and sum(scores[x] for x in (1, 0.5, 0)) == 100,
            f"Score mismatch in #{test}",
        )
        penta = Counter(sum(p["dev_points"]) * 2 for p in pairs)
        check(
            [penta[i] for i in range(5)] == res["penta"],
            f"Paired score mismatch in #{test}",
        )
    books = [set(t["openings"]) for key, t in trials.items() if key != DIRECT]
    check(all(b == books[0] for b in books), "Different external openings")
    if books and DIRECT in trials:
        check(books[0].isdisjoint(trials[DIRECT]["openings"]), "Reused direct openings")
    return hashes


def ratings(trials):
    """Each local player has its own calibration. Only JEPAfish anchors the field."""
    result = {}
    for dev in MODELS:
        legs = []
        for name in (*LADDER, *FIELD):
            if (dev, name) not in trials or (dev == BENCHMARK and name in FIELD):
                continue
            trial = trials[dev, name]
            # A different scheduling seed may shuffle a shared opening book.
            pairs = sorted(trial["pairs"], key=lambda p: p["opening"])
            legs.append(dict(trial, pairs=pairs, openings=[p["opening"] for p in pairs]))
        estimates = local_ratings(legs)
        if CANDIDATE in estimates:
            result[dev] = estimates.pop(CANDIDATE)
            if dev == RELEASE:
                result.update(estimates)
    return result


def paired_field(trials):
    """Resample openings, keeping both colors, both models and all rivals together."""
    rivals = [name for name in FIELD if all((dev, name) in trials for dev in MODELS)]
    if not rivals:
        return None

    def scores(dev):
        by_opening = Counter()
        for name in rivals:
            for pair in trials[dev, name]["pairs"]:
                by_opening[pair["opening"]] += sum(pair["dev_points"])
        return np.array([by_opening[k] for k in sorted(by_opening)]) * (50 / len(rivals))

    fish, benchmark = scores(RELEASE), scores(BENCHMARK)
    gap = fish - benchmark
    draws = np.random.default_rng(701).choice(gap, size=(REPS, len(gap)))
    low, high = np.quantile(draws.mean(axis=1), [0.025, 0.975], method="inverted_cdf")
    return {
        "opponents": len(rivals),
        "openingPairs": len(gap),
        "gamesPerEngine": len(gap) * 2 * len(rivals),
        "fishScorePct": rnd(fish.mean()),
        "benchmarkScorePct": rnd(benchmark.mean()),
        "deltaPp": rnd(gap.mean()),
        "loPp": rnd(low),
        "hiPp": rnd(high),
        "resamples": REPS,
    }


def measurements(hashes, final):
    shared = read(COMMON) if COMMON.exists() else {}
    memory = read(MEMORY) if MEMORY.exists() else {}
    if final:
        check(
            shared.get("complete") and len(shared["positions"]) == 48,
            "Incomplete shared-board measurements",
        )
        method = shared["method"]
        check(
            method["nodes"] == 60000
            and method["ms"] == 20
            and method["judge"] == "Stockfish 19"
            and method["judge_sha256"] == hashes["Stockfish 19"]["base"],
            "Shared judge changed",
        )
        for name in (*MODELS, *FIELD):
            entry = shared["engines"][name]
            check(
                entry["n"] == 48
                and entry["sha256"] == hashes[name]
                and all(name in p["choices"] for p in shared["positions"]),
                f"Invalid shared-board measurements for {name}",
            )
        check(
            all(memory.get(name, 0) > 0 for name in MODELS),
            "Missing local memory measurements",
        )
    return shared, memory


def footprint(name, group):
    if name == GPT:
        exe = ROOT / ".rivals" / FIELD[GPT]
        weights = 424512 * 4
        size = None
        if exe.is_file() and exe.with_suffix(".bin").is_file():
            size = exe.stat().st_size + exe.with_suffix(".bin").stat().st_size
        return (424512, mb(weights), mb(size), "https://huggingface.co/LLM-course/ChessDux",
                "GPT-style move model. Our UCI adapter restricts predictions to legal moves. No tree search.")
    if name not in MODELS:
        return specs(name, group)
    files = [ROOT / "models" / MODELS[name][0]]
    if name == RELEASE:
        files.append(files[0].with_suffix(".nnue.pred"))
        exe = ROOT / "engine/JEPAfish-v1.exe"
        notes = "Portable release with three predictors. Only one runs per root."
    else:
        exe = ROOT / "engine/jepa.exe"
        notes = "Supervised evaluator and the same search without a predictor."
    # Partial previews can be requested while one of the models is still training.
    weights = sum(p.stat().st_size for p in files) if all(p.exists() for p in files) else None
    size = weights + exe.stat().st_size if weights and exe.is_file() else None
    return (
        weights // 4 if weights else None,
        mb(weights),
        mb(size),
        "engine/README.md",
        notes,
    )


def judge(trial, hashes, final, directory=JUDGE):
    res = trial["results"]
    test = res["id"]
    path = directory / f"{test}.json"
    scored = read(path) if path.exists() else {}
    audit = directory / f"{test}.verified"
    verified = audit.is_file() and audit.stat().st_size > 0
    if final:
        check(
            verified and scored.get("complete"),
            f"Incomplete audit or judging in #{test}",
        )
    if not scored.get("complete"):
        return {}, verified
    inputs = scored["inputs"]
    method = inputs["method"]
    check(
        scored["test_id"] == test
        and scored["games"] == len(scored["records"]) == 100
        and method["judge"] == "Stockfish 19"
        and method["nodes"] == 12000
        and method["cap_cp"] == 1000
        and inputs["match_sha256"] == hash_file(RUNS / f"match-{test}.json"),
        f"Unexpected ACPL inputs in #{test}",
    )
    if "Stockfish 19" in hashes:
        check(
            method["judge_sha256"] == hashes["Stockfish 19"]["base"],
            f"Judge changed in #{test}",
        )
    for side in ("dev", "base"):
        check(scored[side]["label"] == res[side], f"Stale ACPL labels in #{test}")
        if final:
            check(
                metrics(scored["records"], side, res[side]) == scored[side],
                f"ACPL summary mismatch in #{test}",
            )
    return scored, verified


def verified_readings(trial, scored, pack, directory=JUDGE):
    """Verify the replay bundle hashed by the judge while collecting telemetry."""
    res = trial["results"]
    test = res["id"]
    digest = hashlib.sha256()
    pgn = []

    def inspect(num, raw, replay):
        digest.update(hashlib.sha256(raw).hexdigest().encode())
        check(
            (replay["testId"], replay["gameNumber"]) == (test, num),
            f"Wrong replay ID for #{test}/{num}",
        )
        body = published(replay["pgn"]).strip()
        head = dict(re.findall(r'^\[(\w+) "([^"]*)"\]$', body, flags=re.MULTILINE))
        names = res["dev"], res["base"]
        pair = trial["pairs"][(num - 1) // 2]
        record = scored["records"][num - 1]
        check(
            (head["White"], head["Black"]) == (names if num % 2 else names[::-1])
            and head["Opening"] == pair["opening"] == record["opening"]
            and record["game"] == num,
            f"Wrong labels or opening in #{test}/{num}",
        )
        white = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[head["Result"]]
        point = white if num % 2 else 1 - white
        check(
            point == pair["dev_points"][(num - 1) % 2],
            f"Result mismatch in #{test}/{num}",
        )
        pgn.append(body)

    stats = telemetry(test, trial, directory, inspect_replay=inspect)
    check(
        digest.hexdigest() == scored["inputs"]["replays_sha256"],
        f"Stale judge in #{test}",
    )
    if pack is not None and res["base"] not in LADDER:
        pack[test] = "\n\n".join(pgn) + "\n"
    return stats


NOTES = [
    f"JEPAfish and Benchmark NNUE each play 100 games against each of {len(FIELD)} outside rivals. Their totals cover the external field only. Rival rows show their games against JEPAfish. The 100 games between the two local engines are reported separately.",
    "Each local engine has its own logistic Elo fit against Stockfish 19 set to 1900, 2200, 2500 and 2800. These 800 calibration games are separate from the field and direct match. Rival ratings use their scores against JEPAfish. All estimates apply only to these conditions.",
    "Local 95% intervals resample opening pairs 5,000 times in parallel across the four reference settings and field. Match intervals come from OpenBench. A perfect sweep has no finite Elo estimate. A one-sided 95% bound on winning both games of an opening pair gives a conservative lower bound on the gap. Blank cells mean unavailable or unbounded estimates.",
    "Each pair reverses colors. Both engines request 20 ms per move, one thread and a 16 MiB hash where available. Parallel OpenBench games have a 300-ply cap, no time forfeits and no score adjudication. Recorded wall times include UCI overhead.",
    "The field and calibration use the same 50 openings. The direct match uses 50 separate starts. Positions from these validation games can also occur in the training games.",
    "The paired field gap subtracts Benchmark NNUE’s score from JEPAfish’s score in percentage points. Each of 5,000 bootstrap samples draws 50 openings with replacement, keeping both colors, both engines and all shared rivals together. The 95% interval measures opening variation for these opponents and trained weights.",
    "Stockfish 19 judges up to two non-forced decisions per player per game after the book, one in each half. The judge spends 12,000 nodes separately on the best and forced played move. Loss is capped at 1,000 cp. Using Stockfish as judge can favor its own play.",
    "Game ACPL averages sampled decisions across the relevant games. Shared ACPL compares the same 48 validation boards at 20 ms per move, judged at 60,000 nodes. Position difficulty can differ substantially between opponents.",
    "One MB is 1,000,000 bytes. Disk size counts the executable, required weights and local libraries. Peak MiB measures Windows working set in a separate run. System runtimes are excluded from disk size.",
    "JEPAfish forecasts four, six or eight plies and scores each root move. Both local engines use iterative alpha-beta search and a 50/50 blend of neural and rule-based evaluation. Benchmark NNUE uses supervised training without a forecast.",
    "TinyPawn, ChessDux and ChessJEPA use fixed policies. ChessJEPA needs Python and CUDA, excluded from the disk count. Lc0 runs on CPU. Depth, node counts and throughput have different meanings across these architectures.",
]


def build(trials, final=False, pack=None):
    hashes = validate(trials, final)
    shared, memory = measurements(hashes, final)
    elo = ratings(trials)
    JUDGE.mkdir(exist_ok=True)
    rows, calibrations = [], []
    legs = {dev: [] for dev in MODELS}
    totals = {dev: Counter() for dev in MODELS}
    stats = {dev: Counter() for dev in MODELS}
    samples = {dev: [] for dev in MODELS}

    def row(name, group, counters, score, accuracy, opponent):
        result = engine_row(
            name,
            group,
            counters,
            score,
            accuracy,
            footprint(name, group),
            elo.get(name),
            shared.get("engines", {}).get(name, {}),
            memory.get(name),
            opponent,
        )
        result["sweepBound"] = None
        if opponent in MODELS and result["scorePct"] in (0, 100):
            result["sweepBound"] = sweep_bound(score["games"]) * (1 if score["wins"] else -1)
        return result

    # Keep the same order for both panels even when workers finish out of order.
    for dev in MODELS:
        for name in (*FIELD, BENCHMARK, *LADDER):
            if (dev, name) not in trials:
                continue
            t = trials[dev, name]
            res = t["results"]
            test = res["id"]
            group = "Reference" if name in LADDER else "Benchmark" if name == BENCHMARK else "External"
            strict = final or pack is not None
            judged, verified = judge(t, hashes, strict)
            readings = verified_readings(t, judged, pack) if strict else telemetry(test, t, JUDGE)
            own, rival = Counter(readings["dev"]), Counter(readings["base"])
            check(min(own["moves"], rival["moves"]) > 0, f"Missing telemetry in #{test}")
            if dev == RELEASE:
                check(
                    own["h4"] + own["h6"] + own["h8"] == own["moves"],
                    f"Invalid forecast count in #{test}",
                )
            else:
                check(not own["predictions"], f"Forecasts in control #{test}")
            score = {
                "games": res["games"],
                "wins": res["losses"],
                "draws": res["draws"],
                "losses": res["wins"],
            }
            opposing = row(name, group, rival, score, judged.get("base", {}), dev)
            leg = match_row(res, opposing, own, judged, verified)
            leg.update(
                dev=dev,
                n=judged.get("dev", {}).get("n"),
                oppN=opposing["n"],
                sweepBound=-opposing["sweepBound"] if opposing["sweepBound"] else None,
            )
            if group == "Reference":
                leg["url"] = None
                calibrations.append(leg)
                continue
            legs[dev].append(leg)
            if group == "External":
                stats[dev].update(own)
                totals[dev].update({k: res[k] for k in ("games", "wins", "draws", "losses")})
                samples[dev].extend(judged.get("records", []))
                if dev == RELEASE:
                    rows.append(opposing)

    local = []
    for dev in MODELS:
        group = "Candidate" if dev == RELEASE else "Benchmark"
        accuracy = {}
        # Never label a subset as the accuracy for an entire field.
        if samples[dev] and len(samples[dev]) == totals[dev]["games"]:
            accuracy = metrics(samples[dev], "dev", dev)
        local.append(row(dev, group, stats[dev], totals[dev], accuracy, "the external field"))
    counts = {
        "games": sum(m["games"] for group in legs.values() for m in group),
        "fieldGames": sum(t["games"] for t in totals.values()),
        "directGames": sum(m["games"] for m in legs[RELEASE] if m["name"] == BENCHMARK),
        "calibrationGames": sum(m["games"] for m in calibrations),
    }
    if final:
        check(
            [r["games"] for r in local] == [100*len(FIELD)]*2
            and counts["games"] == 100*(2*len(FIELD)+1)
            and counts["calibrationGames"] == 800,
            "Wrong split between field, direct and calibration",
        )
        check(
            [r["parameters"] for r in local] == [399817, 201481]
            and all(r["mb"] and r["n"] for r in local + rows),
            "Incomplete engine sizes or ACPL",
        )
        check(all(r["elo"] is not None for r in local), "Missing local Elo")
    data = {
        "title": RELEASE + " | OpenBench championship",
        "final": final,
        "notes": NOTES
        if final
        else ["Preview of completed tests. Pending measurements are blank.", *NOTES],
        "rows": local + rows,
        "matches": legs[RELEASE],
        "benchmarkMatches": legs[BENCHMARK],
        "calibrations": calibrations,
        "pairedField": paired_field(trials),
        "counts": counts,
        "horizons": {str(h): stats[RELEASE]["h" + str(h)] for h in (4, 6, 8)},
        "biasMoves": stats[RELEASE]["bias"],
    }
    return data, shared


def public_boards(shared):
    """Restrict the shared-board log to these players and portable model paths."""
    keep = set(FIELD) | set(MODELS)
    public = json.loads(json.dumps(shared))
    public["engines"] = {k: v for k, v in public["engines"].items() if k in keep}
    for details in public["engines"].values():
        options = details.get("options", {})
        if "Model" in options:
            options["Model"] = "models/" + Path(options["Model"]).name
    for pos in public["positions"]:
        pos["choices"] = {k: v for k, v in pos["choices"].items() if k in keep}
    return published(json.dumps(public, indent=2))


def archive(path, data, shared, pack, snapshot):
    field = data["matches"] + data["benchmarkMatches"] + data.get("rivalMatches", [])
    check(set(pack) == {m["id"] for m in field}, "Missing or unexpected PGNs")
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        for leg in field + data["calibrations"]:
            test = leg["id"]
            slug = re.sub(r"[^a-zA-Z0-9]+", "-", leg["name"]).strip("-")
            tag = f"{test:03}-{slug}"
            manifest = (RUNS / f"match-{test}.json").read_text(encoding="utf8")
            if leg["group"] == "Reference":
                z.writestr(f"Calibration/{tag}.json", published(manifest))
                continue
            folder = "Direct" if leg["group"] == "Benchmark" else leg["dev"]
            z.writestr(f"{folder}/{tag}.pgn", pack[test])
            z.writestr(f"Manifests/{tag}.json", published(manifest))
            directory = RUNS / "rival-judge" if leg["dev"] in FIELD else JUDGE
            z.writestr(
                f"Judge/{tag}.json",
                published((directory / f"{test}.json").read_text(encoding="utf8")),
            )
        z.writestr("championship.json", snapshot)
        if shared.get("complete"):
            z.writestr("shared-positions.json", public_boards(shared))
        z.write(ROOT / "bench" / BOOK, "openings.txt")
        z.write(ROOT / "bench" / DIRECT_BOOK, "benchmark-opening-pool.txt")
        z.writestr(
            "README.txt",
            "JEPAfish | Local OpenBench championship\n\n"
            "Play at https://justin-diamond.github.io/JEPAfish/?play=1\n\n"
            "The JEPAfish and Benchmark NNUE folders contain each engine's games against the external field. "
            "Direct contains their head-to-head match. For external pairs, look in the first player's folder. "
            "Each file starts with the OpenBench test ID. "
            "Manifests record hashes and paired outcomes. Judge logs list sampled positions and losses. "
            "Calibration contains the separate reference manifests used to estimate local Elo. "
            "Hashes refer to the original local files before display names and paths were standardized.\n\n"
            + "\n\n".join(data["notes"])
            + "\n",
        )
    with ZipFile(path) as z:
        check(z.testzip() is None, "Archive CRC failed")
        games = sum(z.read(n).count(b'[Event "') for n in z.namelist() if n.endswith(".pgn"))
        check(games == data["counts"]["games"], "Archived game count mismatch")


def create(out_dir=PREVIEW, *, final=False, include_archive=False):
    out_dir = Path(out_dir)
    if out_dir.resolve() == ROOT.resolve() and not final:
        raise ValueError("Use a separate --out-dir for partial snapshots")
    pack = {} if final or include_archive else None
    data, shared = build(completed(), final, pack)
    out_dir.mkdir(exist_ok=True, parents=True)
    snapshot = json.dumps(data, indent=2, allow_nan=False) + "\n"
    report = render(data)
    if pack is not None:
        target = out_dir / "Championship-Games.zip"
        temp = target.with_suffix(".zip.tmp")
        archive(temp, data, shared, pack, snapshot)
        temp.replace(target)
    for name, content in (
        ("championship.json", snapshot),
        ("Championship.html", report),
    ):
        target = out_dir / name
        temp = target.with_suffix(target.suffix + ".tmp")
        temp.write_text(content, encoding="utf8", newline="\n")
        temp.replace(target)
    print(out_dir, data["counts"])
    for row in data["rows"][:2]:
        print(
            row["name"],
            "W/D/L",
            row["w"],
            row["d"],
            row["l"],
            "local Elo",
            row["elo"],
            "ACPL",
            row["acpl"],
            "n",
            row["n"],
        )
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--final",
        action="store_true",
        help="Require a complete tournament and produce the ZIP",
    )
    cli.add_argument(
        "--archive",
        action="store_true",
        help="Also package a preview when every finished test is audited",
    )
    cli.add_argument("--out-dir", type=Path, default=PREVIEW)
    args = cli.parse_args()
    create(args.out_dir, final=args.final, include_archive=args.archive)
