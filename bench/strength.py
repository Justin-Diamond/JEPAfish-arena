"""Report local OpenBench gauntlets. Run from the project root after bench/audit.py."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".openbench"))
from OpenBench.stats import Elo

REPS = 5000
SEED = 81


def collect(directory):
    """Keep each matchup separate, and combine only matched ladder settings."""
    groups, skipped = defaultdict(list), []
    for path in sorted(directory.glob("match-*.json"), key=lambda p: int(p.stem[6:])):
        trial = json.loads(path.read_text(encoding="utf8"))
        c, r = trial["config"], trial.get("results")
        if c.get("dev_model") != "arena.nnue" or not c.get("no_feed"):
            continue
        if c["base_mode"] != "external" and c.get("base_model") != "refined.nnue":
            continue
        if not r or r["error"] or r["games"] != c["games"]:
            skipped.append(path.stem)
            continue
        pairs = trial["pairs"]
        scores = [p["dev_points"] for p in pairs]
        hist = Counter(round(sum(p) * 2) for p in scores)
        counts = Counter(s for p in scores for s in p)
        if (
            len(scores) * 2 != r["games"]
            or any(len(p) != 2 for p in scores)
            or [p["opening"] for p in pairs] != trial["openings"]
            or [hist[i] for i in range(5)] != r["penta"]
            or [counts[1], counts[0.5], counts[0]]
            != [r["wins"], r["draws"], r["losses"]]
        ):
            raise ValueError(f"Pair data disagrees with the results in {path.name}")
        h = trial["sha256"]
        key = (
            r["dev"],
            c["dev_mode"],
            c["tc"],
            c.get("base_tc", c["tc"]),
            c["hash"],
            c["max_plies"],
            c.get("no_adjudication"),
            c["jobs"],
            tuple(sorted((k, v) for k, v in h.items() if not k.startswith("base"))),
        )
        groups[key].append(trial)
    return groups, skipped


def fit(levels, points, games):
    """Solve the fixed-slope Elo equation for one or many resamples."""
    lo = np.full(len(points), levels.min() - 10000.0)
    hi = np.full(len(points), levels.max() + 10000.0)
    for _ in range(36):
        mid = (hi + lo) / 2
        predicted = (games / (1 + 10 ** ((levels - mid[:, None]) / 400))).sum(1)
        higher = predicted < points
        lo, hi = np.where(higher, mid, lo), np.where(higher, hi, mid)
    values = (hi + lo) / 2
    values[points <= 0] = -np.inf
    values[points >= games.sum(1)] = np.inf
    return values


def summarize(levels, data):
    """Rows are openings, columns are opponents. Keep both colors and all levels together."""
    games = np.isfinite(data) * 2
    points = np.nansum(data, axis=1)
    rng = np.random.default_rng(SEED)
    n = len(points)
    weights = rng.multinomial(n, np.full(n, 1 / n), size=REPS)
    estimate = fit(levels, np.array([points.sum()]), games.sum(axis=0, keepdims=True))[
        0
    ]
    outcomes = fit(levels, weights @ points, weights @ games)
    low, high = np.quantile(outcomes, [0.025, 0.975], method="nearest")
    return f"{estimate:,.0f} (95% opening bootstrap {low:,.0f} to {high:,.0f})"


def ladder(trials):
    ratings = defaultdict(dict)
    repeated = 0
    for t in trials:
        level = int(t["config"]["base_config"]["UCI_Elo"])
        for pair in t["pairs"]:
            name = pair["opening"]
            if name in ratings[level]:
                repeated += 1
            else:
                ratings[level][name] = sum(pair["dev_points"])
    levels = np.array(sorted(ratings))
    names = sorted({name for row in ratings.values() for name in row})
    data = np.array([[ratings[l].get(n, np.nan) for l in levels] for n in names])
    scores = np.nanmean(data, axis=0) / 2
    informative = np.flatnonzero(
        (scores > 0) & (scores < 1) & (np.nanstd(data, axis=0) > 0)
    )
    ids = ", ".join(str(t["results"]["id"]) for t in trials)
    lines = [f"**Stockfish 19 settings in tests {ids}**", ""]
    if repeated:
        lines += [
            f"Kept the first pair per opening and level. Excluded {repeated} repeated pairs from the fit.",
            "",
        ]
    if len(informative) < 2 or len(names) < 2:
        return lines + [
            "No ladder calibration. At least two distinct levels need variable pair scores.",
            "",
        ]
    bracket = any(
        scores[i] >= 0.5 and scores[j] <= 0.5
        for i in informative
        for j in informative
        if i < j
    )
    if not bracket:
        return lines + [
            "No ladder calibration. The informative levels do not bracket a 50% result in order of increasing difficulty.",
            "",
        ]
    lines += [
        f"All levels fit **{summarize(levels, data)}** on this local scale across {len(names)} distinct openings.",
        "",
    ]
    close = sorted(
        sorted(informative, key=lambda i: abs(scores[i] - 0.5))[
            : min(3, len(levels) - 1)
        ]
    )
    if len(close) >= 2:
        labels = ", ".join(str(levels[i]) for i in close)
        sub = data[:, close]
        sub = sub[~np.isnan(sub).all(axis=1)]
        lines += [
            f"Using only levels {labels} gives **{summarize(levels[close], sub)}**. This is a sensitivity check selected by observed score.",
            "",
        ]
    return lines


def category(t):
    c = t["config"]
    if c["base_mode"] != "external":
        return "Previous Heuristic JEPA"
    options = c.get("base_config", {})
    name = c.get("base_uci", {}).get("name", c["base_label"])
    if (
        options.get("UCI_LimitStrength") is True
        and "UCI_Elo" in options
        and name.startswith("Stockfish 19")
    ):
        return "Stockfish 19 ladder"
    return (
        "Other configured opponents"
        if c.get("base_option")
        else "Unrestricted opponents"
    )


def matchup(t):
    r = t["results"]
    elo, interval = "—", "—"
    if sum(bool(k) for k in r["penta"]) > 1:
        low, point, high = Elo(r["penta"])
        elo = f"{point:+.0f}"
        lower = f"{low:+.1f}" if low > -1199 else "unbounded"
        upper = f"{high:+.1f}" if high < 1199 else "unbounded"
        interval = f"{lower} to {upper}"
    score = (r["wins"] + 0.5 * r["draws"]) / r["games"]
    link = f"[{r['id']}](http://127.0.0.1:8007/test/{r['id']}/)"
    base = r["base"].replace("|", " / ")
    costs = [
        sum(p[side + "_wall_ns"] for p in t["pairs"]) / r["games"] / 1e9
        for side in ("dev", "base")
    ]
    return f"| {link} | {base} | {r['games']} | {r['wins']} / {r['draws']} / {r['losses']} | {score:.2%} | {elo} | {interval} | {costs[0]:.2f} / {costs[1]:.2f} |"


def render(directory=ROOT / "runs"):
    groups, skipped = collect(directory)
    n = sum(t["results"]["games"] for group in groups.values() for t in group)
    lines = [
        "# Heuristic JEPA · OpenBench gauntlet",
        "",
        f"{n:,} completed games. All scores are from the arena model's perspective. Wins count one point and draws half a point. Each opening is played with colors reversed.",
        "",
        "The last column gives average elapsed seconds per game spent waiting for HQ and the opponent, in that order, including UCI overhead. The requested move budget is a search instruction with no time forfeits. Engines may finish early or overrun it. TinyPawn makes a single policy pass regardless of the clock. Compare times within the same row because game lengths vary. [TinyPawn implementation](https://github.com/Xtardy/tinypawn)",
        "",
    ]
    if skipped:
        lines += [f"Excluded incomplete or failed tests — {', '.join(skipped)}.", ""]
    if not n:
        lines += ["No completed eligible tests. No ladder calibration.", ""]
    for key, group in groups.items():
        label, mode, dev_tc, base_tc, mb, cap, no_adj, jobs, hashes = key
        h = dict(hashes)
        lines += [
            f"## {label} · {dev_tc} vs {base_tc}",
            "",
            f"Mode `{mode}`, model `{h['dev'][:12]}`, engine `{h['engine'][:12]}`, book `{h['book'][:12]}`. {jobs} parallel workers, {mb} MiB hash where supported, {cap}-ply cap, score adjudication {'off' if no_adj else 'on'}.",
            "",
        ]
        sections = defaultdict(list)
        ladders = defaultdict(list)
        for t in group:
            kind = category(t)
            sections[kind].append(t)
            if kind == "Stockfish 19 ladder":
                options = dict(t["config"]["base_config"])
                options.pop("UCI_Elo")
                base = {k: v for k, v in t["sha256"].items() if k.startswith("base")}
                ladders[json.dumps([options, base], sort_keys=True)].append(t)
        for kind, rows in sections.items():
            lines += [
                f"### {kind}",
                "",
                "| Test | Opponent | Games | W / D / L | Score | Δ Elo | Paired 95% interval | Seconds per game |",
                "|---|---|---:|---:|---:|---:|---|---:|",
            ]
            rows.sort(
                key=lambda t: t["config"].get("base_config", {}).get("UCI_Elo", 0)
            )
            lines += [matchup(t) for t in rows] + [""]
            if kind == "Stockfish 19 ladder":
                for trials in ladders.values():
                    lines += ladder(trials)
    lines += [
        "## Interpreting the numbers",
        "",
        "MT is requested milliseconds per move. N is the node cap and D is the depth limit. Each row compares only the two players at its stated limits. OpenBench uses five possible opening-pair totals to estimate relative Elo and its nominal interval. A dash means the pairs had no observed variation, including sweeps. Unbounded endpoints indicate that OpenBench clipped its probability to 0.001 or 0.999.",
        "",
        "Stockfish deliberately introduces randomized weaker moves at limited strength. Hardware, time budget and level selection all matter. The fitted numbers apply only to this local Stockfish ladder. They establish no FIDE, online or absolute engine rating. [Stockfish's explanation](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html#how-do-skill-level-and-uci-elo-work) · [TinyPawn's level sensitivity example](https://github.com/Xtardy/tinypawn#against-stockfish)",
        "",
        "The ladder fit solves for the rating R whose total predicted points equal the observed points, using 1 / (1 + 10^((level − R) / 400)) per game. It requires two variable levels bracketing 50%. All completed levels, including sweeps, enter the main fit. The sensitivity fit uses up to three variable levels closest to 50%, leaving out at least one level.",
        "",
        f"Bootstrap intervals resample opening names {REPS:,} times with replacement (NumPy seed {SEED}). Each sampled opening carries its two colors at every level together. The intervals describe opening-sample uncertainty only. They exclude systematic calibration error, training variation and the effects of changing hardware. Regenerate with `.venv/Scripts/python bench/strength.py` using local match manifests and the pinned OpenBench installation.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    report = render()
    (ROOT / "STRENGTH.md").write_text(report, encoding="utf8")
    sys.stdout.reconfigure(encoding="utf8")
    print(report)
