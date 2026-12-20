"""Combine completed, comparable OpenBench tests with matched move samples."""

import argparse
import json
import math
from pathlib import Path
from collections import Counter
from statistics import mean
from zipfile import ZipFile

import numpy as np
from championship import CANDIDATE, FIELD, LOCAL, LADDER, ROOT
from score_championship import completed, out, RUNS
from strength import fit

SITE = "https://justin-diamond.github.io/JEPAfish/"
UCI = SITE + "?games={}"
RELEASE = "JEPAfish"
DISPLAY = {
    CANDIDATE: RELEASE,
    "HQ supervised": "Benchmark NNUE",
    "HQ tuned": "JEPA evaluation only",
    "HQ guided": "JEPA move ordering (4 plies)",
    "HQ foresight": "JEPA scoring (4 plies)",
    "HQ fixed6 guided": "JEPA move ordering (6 plies)",
    "HQ fixed6 foresight": "JEPA scoring (6 plies)",
    "HQ flex6 guided": "JEPA move ordering (4/6/8 plies)",
    "HQ flex guided": "JEPA move ordering (2/4/8 plies)",
    "HQ flex foresight": "JEPA scoring (2/4/8 plies)",
    "HQ Heuristic JEPA": "JEPA with original search",
}


def display(name):
    return DISPLAY.get(name, name)


INVENTORY = json.loads((ROOT / "bench/rival_architectures.json").read_bytes())
REPS = 5000


def read(p):
    return json.loads(p.read_bytes())


def rnd(v, d=2):
    return (
        round(float(v), d)
        if isinstance(v, (int, float, np.number)) and math.isfinite(v)
        else None
    )


def mb(n):
    return rnd(n / 1e6, 5) if n is not None else None


def specs(name, group):
    if name == "ChessJEPA Difference":
        meta = ROOT / "bench/chessjepa_rival.json"
        if meta.exists():
            data = read(meta)
            return (
                data["parameters"],
                mb(data["weightBytes"]),
                mb(data.get("deployBytes")),
                data["sources"][0],
                data["notes"],
            )
        return (
            1357764,
            None,
            None,
            "https://github.com/Antix5/ChessJEPA",
            "Fixed-work adapter. See JEPA_RIVALS.md.",
        )
    if group in ("External", "Reference"):
        item = INVENTORY["Stockfish 19" if group == "Reference" else name]
        notes = item["architecture"]
        if name.startswith("TinyPawn"):
            notes += ". One policy pass, ignores clock."
        if name.startswith("Lc0"):
            notes += ". CPU DNNL and the bundled 791556 net. Very short budget."
        return (
            item["parameters"],
            mb(item["weightBytes"]),
            mb(item["deployBytes"]),
            item["sources"][0],
            notes,
        )
    model, mode = ("flex6", "foresight") if group == "Candidate" else LOCAL[name]
    path = ROOT / "models" / (model + ".nnue")
    files = [
        p
        for p in (path, Path(str(path) + ".pred"), Path(str(path) + ".add"))
        if p.is_file()
    ]
    total = sum(p.stat().st_size for p in files)
    exe = (ROOT / "engine/jepa.exe").stat().st_size
    notes = f"{display(name)}. Size includes all loaded weights."
    if group == "Candidate":
        with ZipFile(ROOT / "release/JEPAfish-v1.zip") as f:
            exe = next(x.file_size for x in f.infolist() if x.filename.endswith(".exe"))
        notes = "Portable release. Uses one of three forecasters per root. Match engine includes additional dashboard diagnostics."
    return total // 4, mb(total), mb(total + exe), "engine/README.md", notes


def telemetry(test, m, cache_dir=out, *, inspect_replay=None):
    # Cache scalars only. The audited replays remain the source of truth.
    fp = RUNS / "replays" / f"{test}-1.json"
    cache = cache_dir / f"telemetry-{test}.json"
    if inspect_replay is None and cache.exists() and cache.stat().st_mtime >= fp.stat().st_mtime:
        return read(cache)
    stats = {"dev": Counter(), "base": Counter()}
    for num in range(1, m["results"]["games"] + 1):
        raw = (fp.parent / f"{test}-{num}.json").read_bytes()
        replay = json.loads(raw)
        if inspect_replay is not None:
            inspect_replay(num, raw, replay)
        frames = replay["frames"]
        for c in stats.values():
            c["games"] += 1
            c["plies"] += len(frames) - 1
        for ply, frame in enumerate(frames[:-1]):
            e = frame["engines"][ply % 2]
            if not e or e.get("ply") != ply:
                continue
            c = stats["dev" if ply % 2 == (num - 1) % 2 else "base"]
            c["moves"] += 1
            for field in ("depth", "seldepth", "nodes", "horizon", "predictions"):
                if e.get(field) is not None:
                    c[field] += e[field]
                    c[field + "N"] += 1
            if e.get("horizon"):
                c["h" + str(e["horizon"])] += 1
            if e.get("forecastBiasCp"):
                c["bias"] += 1
            if e.get("mate") is not None:
                c["mateReports"] += 1
    for side, c in stats.items():
        c["wallNS"] = sum(p[side + "_wall_ns"] for p in m["pairs"])
    cache.write_text(json.dumps(stats))
    return stats


def local_ratings(matches):
    refs = [m for m in matches if m["results"]["base"] in LADDER]
    levels = np.array([LADDER[t["results"]["base"]] for t in refs])
    if set(levels) != set(LADDER.values()):
        return {}
    # Resample a common opening index across all legs to preserve correlated outcomes.
    rng = np.random.default_rng(701)
    names = refs[0]["openings"]
    assert len(names) == 50 and all(t["openings"] == names for t in refs)
    draws = rng.integers(len(names), size=(REPS, len(names)))

    def points(t):
        values = np.array([sum(p["dev_points"]) for p in t["pairs"]])
        return values

    base = np.stack([points(t) for t in refs], axis=1)
    counts = np.full((1, len(refs)), 2 * len(names))
    estimate = fit(levels, np.array([base.sum()]), counts)[0]
    anchor = fit(levels, base[draws].sum((1, 2)), np.repeat(counts, REPS, axis=0))

    def limits(samples):
        return [
            rnd(x, 0)
            for x in np.quantile(samples, [0.025, 0.975], method="inverted_cdf")
        ]

    ratings = {CANDIDATE: [rnd(estimate, 0), *limits(anchor)]}
    for t in matches:
        name = t["results"]["base"]
        if name in LADDER:
            ratings[name] = [LADDER[name], None, None]
            continue
        vals = points(t)
        independent = t["config"]["book"] == "retest100.txt"
        if independent:
            assert not set(t["openings"]).intersection(names)
        else:
            assert t["openings"] == names[: len(vals)]
        p = vals.mean() / 2
        if not 0 < p < 1:
            continue
        # Shorter tests share the sampled opening weights on their subset.
        sampled = rng.integers(len(vals), size=(REPS,len(vals))) if independent else draws
        mask = sampled < len(vals)
        draw_counts = mask.sum(1)
        pts = np.append(vals, np.zeros(len(names) - len(vals)))[sampled].sum(1)
        keep = draw_counts > 0
        prop = pts[keep] / (2 * draw_counts[keep])
        with np.errstate(divide="ignore"):
            uncertainty = anchor[keep] + 400 * np.log10((1 - prop) / prop)
        ratings[name] = [
            rnd(estimate + 400 * math.log10((1 - p) / p), 0),
            *limits(uncertainty),
        ]
    return ratings


def group_for(name):
    if name == CANDIDATE:
        return "Candidate"
    if name in LOCAL:
        return "Internal"
    if name in LADDER:
        return "Reference"
    return "External"


def sweep_bound(games):
    """Lower 95% limit on the absolute gap after winning every opening pair."""
    p = 0.05 ** (2 / games)
    return math.floor(400 * math.log10(p / (1 - p)))


def engine_row(name, group, c, s, a, footprint, rating, reference, peak, opponent="the candidate"):
    """Report the engine's own results, telemetry and judged decisions."""
    params, weights, size, source, notes = footprint
    elo, lower, upper = rating or (None, None, None)

    def avg(field):
        return rnd(c[field] / c[field + "N"]) if c[field + "N"] else None

    if s["games"] and s["games"] in (s["wins"], s["losses"]):
        # With all opening pairs swept, the exact one-sided 95% lower
        # limit for sweep probability also bounds expected score below.
        bound = sweep_bound(s["games"])
        direction = "ahead of" if s["wins"] else "behind"
        notes += f" All pairs swept. The one-sided 95% bound places this engine at least {bound} Elo {direction} {opponent}. No finite point estimate."
    if name in LADDER:
        notes += " Reference setting only."
    n = a.get("n")
    return dict(
        name=display(name),
        group=group,
        elo=elo,
        eloLo=lower,
        eloHi=upper,
        mb=size,
        parameters=params,
        peakMiB=rnd(peak),
        commonN=reference.get("n"),
        commonACPL=rnd(reference.get("acpl")),
        commonBestPct=rnd(reference.get("best_pct")),
        weightMB=weights,
        acpl=rnd(a.get("acpl")),
        n=n,
        bestPct=rnd(a.get("best_pct")),
        ge50Pct=rnd(a.get("ge50_pct")),
        ge100Pct=rnd(a.get("ge100_pct")),
        ge200Pct=rnd(a.get("ge200_pct")),
        medianCp=a.get("median_cp"),
        games=s["games"],
        w=s["wins"],
        d=s["draws"],
        l=s["losses"],
        scorePct=rnd(100 * (s["wins"] + s["draws"] / 2) / s["games"])
        if s["games"]
        else None,
        depth=avg("depth"),
        seldepth=avg("seldepth"),
        nodes=avg("nodes"),
        nps=round(c["nodes"] * 1e9 / c["wallNS"])
        if c["wallNS"] and c["nodesN"] == c["moves"]
        else None,
        ms=rnd(c["wallNS"] / 1e6 / c["moves"], 3) if c["moves"] else None,
        plies=rnd(c["plies"] / c["games"], 1) if c["games"] else None,
        source=source,
        notes=notes,
        moves=c["moves"],
        horizon=avg("horizon"),
        forecasts=avg("predictions"),
        acplCI=a.get("ci95_cp"),
    )


def match_row(res, row, dev, judged, verified):
    """Report an opening-paired match from the challenger's perspective."""
    test, name = res["id"], res["base"]
    gap = res.get("openbench_elo_lower_point_upper")
    lo, delta, hi = (
        [rnd(x, 1) for x in gap]
        if gap and row["scorePct"] not in (0, 100)
        else [None] * 3
    )
    # OpenBench clips probabilities to .001 and .999 before taking logs.
    if lo is not None and lo <= -1199.8:
        lo = None
    if hi is not None and hi >= 1199.8:
        hi = None
    return dict(
        id=test,
        name=display(name),
        group=row["group"],
        games=res["games"],
        w=res["wins"],
        d=res["draws"],
        l=res["losses"],
        scorePct=rnd(100 - row["scorePct"]),
        delta=delta,
        lo=lo,
        hi=hi,
        ms=rnd(dev["wallNS"] / dev["moves"] / 1e6, 3),
        oppMs=row["ms"],
        acpl=rnd(judged.get("dev", {}).get("acpl")),
        oppAcpl=row["acpl"],
        url=UCI.format(test),
        verified=verified,
        notes=row["notes"],
    )


def create(final=False):
    out.mkdir(parents=True, exist_ok=True)
    trials = []
    seen = set()
    for test, name in completed():
        assert name not in seen, (test, name)
        seen.add(name)
        m = read(RUNS / f"match-{test}.json")
        assert m["config"]["dev_mode"] == "foresight" and m["config"]["tc"] == "MT=20"
        trials.append(m)
    assert all(
        len({t["sha256"][key] for t in trials}) <= 1
        for key in ["book", "dev", "dev_pred", "engine"]
    )
    # The full research study keeps the original 40-game control. Replace it
    # only in the release lineup, after checking engine and weight identity.
    replacement = RUNS / "match-133.json"
    if replacement.exists():
        update = read(replacement)
        original = next(t for t in trials if t["results"]["base"]=="HQ supervised")
        config, res = update["config"], update["results"]
        assert config["book"]=="retest100.txt" and res["id"]==133 and res["games"]==100 and not res["error"]
        assert (res["dev"],res["base"])==(RELEASE,"Benchmark NNUE")
        for key in ("tc","dev_mode","base_mode","hash","base_model","dev_model","max_plies","no_adjudication"):
            assert config[key]==original["config"][key],key
        for key in ("engine","dev","dev_pred","base"):
            assert update["sha256"][key]==original["sha256"][key],key
        trials[trials.index(original)] = dict(update,results=dict(res,base="HQ supervised"))
    ratings = local_ratings(trials)
    common = read(RUNS / "common.json") if (RUNS / "common.json").exists() else {}
    memory = read(RUNS / "memory.json") if (RUNS / "memory.json").exists() else {}
    if final:
        assert common.get("complete")
    rows, matches, all_moves, all_stats, total = [], [], [], Counter(), Counter()

    def entry(name, c, s, a):
        group = group_for(name)
        reference = common.get("engines", {}).get(name, {})
        if final and group != "Reference":
            assert reference["n"] == 48, name
        return engine_row(name, group, c, s, a, specs(name, group),
                          ratings.get(name), reference, memory.get(name))

    for m in trials:
        res = m["results"]
        test, name = res["id"], res["base"]
        info = telemetry(test, m)
        dev, base = Counter(info["dev"]), Counter(info["base"])
        assert min(dev["moves"], base["moves"]) > 0
        assert dev["h4"] + dev["h6"] + dev["h8"] == dev["moves"]
        file = out / f"{test}.json"
        judged = read(file) if file.exists() else {}
        verified = (out / f"{test}.verified").is_file()
        if final:
            assert verified and judged.get("complete"), test
        if not judged.get("complete"):
            judged = {}
        if judged:
            assert (
                judged["inputs"]["method"]["nodes"] == 12000
                and judged["base"]["label"] in (name, display(name))
            )
        score = dict(
            games=res["games"],
            wins=res["losses"],
            draws=res["draws"],
            losses=res["wins"],
        )
        row = entry(name, base, score, judged.get("base", {}))
        rows.append(row)
        if row["group"] == "External":
            all_stats.update(dev)
            total.update({k: res[k] for k in ("games", "wins", "draws", "losses")})
            for game in judged.get("records", []):
                all_moves.extend(mv for mv in game["samples"] if mv["side"] == "dev")
        matches.append(match_row(res, row, dev, judged, verified))
    agg = {}
    if all_moves:
        loss = np.array([x["loss_cp"] for x in all_moves])
        agg = dict(
            n=len(loss),
            acpl=float(loss.mean()),
            median_cp=float(np.median(loss)),
            best_pct=100 * mean(x["match"] for x in all_moves),
            **{f"ge{k}_pct": 100 * np.mean(loss >= k) for k in [50, 100, 200]},
        )
    rows.insert(0, entry(CANDIDATE, all_stats, total, agg))
    notes = [
        "JEPAfish totals cover the 15 external opponents only. The separate Benchmark NNUE match uses a supervised control. Each rival row reports its own results against JEPAfish.",
        "Local Elo uses a logistic fit to Stockfish 19 UCI settings 1900, 2200, 2500 and 2800. Rival Elo uses the direct score against the candidate. The estimates apply to this experiment only.",
        "Local 95% intervals resample opening pairs 5,000 times across tests. Match intervals are OpenBench estimates. A sweep has no finite Elo estimate. Its conservative one-sided 95% bound uses the frequency of sweeping both games of an independent pair. Empty cells represent unavailable or unbounded results.",
        "All games request 20 ms per move, one engine thread and 16 MiB hash where supported. OpenBench runs multiple pairs in parallel with reversed colors, no time forfeits or score adjudication, and a 300-ply cap. Elapsed times include UCI overhead.",
        "A full-strength Stockfish 19 judge spends 12,000 nodes separately on the best and forced played move. Up to two post-book, non-forced decisions per side per game are sampled across the first and second halves. Loss is capped at 1,000 cp. Judging with Stockfish can favor its own play.",
        "MB counts 1,000,000 bytes. Runtime includes executable, required weights and local libraries. System runtimes are excluded. Project models include the loaded predictor when present. The candidate uses its portable build size.",
        "The forecast covers four, six or eight plies. Time-limited iterative alpha-beta search controls depth independently and uses the 50/50 neural and rule-based evaluator.",
        "TinyPawn and ChessJEPA run fixed policies. Lc0 uses CPU DNNL at a short budget. Node counts, depth and NPS differ by engine architecture.",
        "The external field uses 50 paired starts. Benchmark NNUE uses a separate 50 starts, resampled independently in rating intervals. These validation games can share common opening positions with training.",
        "Shared ACPL and shared best-move agreement compare the same 48 validation boards at 20 ms per move, judged by Stockfish 19 at 60,000 nodes. These exclude the four calibration settings. Game ACPL depends on which positions arose in each pairing.",
        "Peak MiB is a separate Windows process working-set measurement for the portable candidate and native rivals. It includes the loaded network and search table where applicable. ChessJEPA requires a Python and CUDA environment, excluded from the disk count.",
    ]
    result = dict(
        title=RELEASE + " | OpenBench championship",
        notes=notes,
        rows=rows,
        matches=matches,
        final=final,
        horizons={str(k): all_stats["h" + str(k)] for k in (4, 6, 8)},
        biasMoves=all_stats["bias"],
    )
    if final:
        assert set(FIELD) | set(LOCAL) | set(LADDER) == seen
        (RUNS / "all-tests.json").write_text(
            json.dumps(result, indent=2, allow_nan=False), encoding="utf8"
        )
    # Retain all experiments in the local lab. Expose only the final lineup.
    for key in ("rows", "matches"):
        result[key] = [
            dict(item, group="Benchmark") if item["name"] == "Benchmark NNUE" else item
            for item in result[key]
            if item["name"] == "Benchmark NNUE"
            or item["group"] in ("External", "Candidate")
        ]
    if final:
        assert (
            len(result["matches"]) == 16
            and sum(m["games"] for m in result["matches"]) == 1600
        )
    (ROOT / "championship.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    print(
        "Matches",
        len(matches),
        "games",
        sum(t["games"] for t in matches),
        "judged",
        sum(bool(t["acpl"] is not None) for t in matches),
        "local Elo",
        ratings.get(CANDIDATE),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--final", action="store_true")
    create(p.parse_args().final)
