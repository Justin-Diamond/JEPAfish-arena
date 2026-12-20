"""Reproduce the initial research summary. Only merge non-overlapping, matched test arms."""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(".openbench").resolve()))
from OpenBench.stats import Elo


def collect():
    groups = defaultdict(list)
    total = 0
    skipped = []
    for p in sorted(
        Path("runs").glob("match-*.json"), key=lambda p: int(p.stem.split("-")[1])
    ):
        trial = json.loads(p.read_text())
        cfg = trial["config"]
        r = trial.get("results")
        if cfg["tc"] not in ("N=8000", "MT=18"):
            continue
        if not r or r["error"] or r["games"] != cfg["games"]:
            skipped.append(p.stem)
            continue
        total += cfg["games"]
        protocol = "Confirmation" if cfg.get("no_adjudication") else "Screen"
        if cfg["tc"] == "MT=18":
            protocol = "Timed, 18 ms per move"
        key = (
            protocol,
            r["dev"],
            r["base"],
            cfg["dev_mode"],
            cfg["base_mode"],
            cfg["max_plies"],
            cfg["hash"],
            *(
                trial["sha256"].get(k)
                for k in (
                    "engine",
                    "dev",
                    "dev_pred",
                    "dev_add",
                    "base",
                    "base_pred",
                    "base_add",
                )
            ),
        )
        if any(set(trial["openings"]) & set(t["openings"]) for t in groups[key]):
            key = (*key, r["id"])
        groups[key].append(trial)
    return groups, total, skipped


def render():
    groups, total, skipped = collect()
    lines = [
        "# OpenBench results",
        "",
        "For the optimized engine, see the [performance and depth study](OPTIMIZATION.md), [external matches and local calibration](STRENGTH.md) and [forecast horizon tests](HORIZONS.md). The count here covers only the 8,000-node and 18 ms experiments.",
        "",
        f"{total:,} completed games. The fixed-node cap is 8,000 per move except for the separately listed timed tests. One-ply configurations stop after evaluating the legal children. The two engines trade colors for each opening. Excluded incomplete or failed runs include {', '.join(skipped) or 'none'}.",
        "",
    ]
    for kind in ("Confirmation", "Timed, 18 ms per move", "Screen"):
        lines.extend(
            [
                f"## {kind}",
                "",
                "| OpenBench | Challenger | Opponent | Games | W / D / L | Score | Δ Elo | 95% interval |",
                "|---|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for key, group in groups.items():
            if key[0] != kind:
                continue
            results = [g["results"] for g in group]
            w, d, l = [sum(r[k] for r in results) for k in ("wins", "draws", "losses")]
            bins = [sum(v) for v in zip(*(r["penta"] for r in results))]
            assert sum(bins) * 2 == w + d + l
            tests = ", ".join(
                f"[{r['id']}](http://127.0.0.1:8007/test/{r['id']}/)" for r in results
            )
            n = w + d + l
            elo, interval = "—", "—"
            if sum(v > 0 for v in bins) > 1:
                low, point, high = Elo(bins)
                elo = f"{round(point):+d}"
                interval = f"{low:+.1f} to {high:+.1f}"
            lines.append(
                f"| {tests} | {key[1]} | {key[2]} | {n} | {w} / {d} / {l} | {(w + d / 2) / n:.1%} | {elo} | {interval} |"
            )
        lines.append("")
    lines += [
        "## Findings",
        "",
        "### Optimized Heuristic JEPA",
        "",
        "The expanded training run improved the standard hybrid at the same node cap (test 37). The tuned search also improved the new model under this cap (test 38). Test 44 compares the combined changes under a clock. See the performance study for timing, depth and interpretation.",
        "",
        "### Replacing space with pawn structure",
        "",
        "The new Activity target averages space and piece mobility on a common scale. Structural measures pawn soundness with penalties for doubled, isolated and backward pawns. Material and king safety use the same targets as before. The dashboard identifies mixed concept sets so their activity scores can be distinguished.",
        "",
        "| Static evaluator | Original MAE in pawns | Structural MAE in pawns |",
        "|---|---:|---:|",
        "| Four weighted concepts | 1.998 | 1.991 |",
        "| Four plus learned residual | 1.437 | 1.434 |",
        "| End-to-end neural value before rule-based blending | 1.425 | 1.418 |",
        "",
        "All rows use the same 106,199 validation positions. Tests 33 and 36 keep the encoder fixed and compare the four terms without and with a separately fitted residual. Test 34 failed during submission and contributes no games. Test 36 reruns its complete schedule. Test 35 changes the training targets from the first epoch with the same seed, data, seven epochs and 50% rule-based blend as the reference. Each completed matchup uses the same 300 opening pairs. The estimates should be interpreted separately.",
        "",
        "Training the encoder with the new targets reduced Structural error from 6.04 to 2.85 on a 100-point scale. The new end-to-end model also reduced average normalized four-ply concept error from 0.06905 for copying the current values to 0.06675 for its refined forecast. That average spans a different set of concepts than the original model.",
        "",
        "### Learned residual",
        "",
        "JEPA + rule-based was the original reference engine. The five-term evaluator on its own scored 28% at 8,000 nodes per move (test 28) and 40% at 18 ms per move (test 30) against that reference. These comparisons change both the neural evaluator and the use of rule-based chess rules.",
        "",
        "With the same 50% rule-based blend on both sides, Residual + rule-based scored 47% on the first 100 opening pairs (test 31) and 49.25% on 200 additional pairs (test 32). Across 600 games the 48.5% score leaves a small gain or loss plausible. The extra sample was chosen after seeing the first result. Treat the pooled interval as exploratory.",
        "",
        "The residual itself helped. Against the same four weighted concept outputs with the residual set to zero, it scored 80.6% (test 29). Mean absolute error on 106,199 validation positions fell from 2.00 to 1.44 pawns. The correction can include bias and errors in concept estimates. These tests cannot identify a specific missing concept.",
        "",
        "### Earlier experiments",
        "",
        "The strongest evidence for JEPA was with a shared 50% rule-based evaluation blend. That advantage was smaller under a second training seed, and the short timed test tied. Treat it as a candidate for larger trials. The plain evaluator was competitive, while root guidance and multiple training horizons did not show a repeatable gain.",
        "",
        "On 106,199 validation positions, four-ply JEPA reduced latent MSE from 0.01327 for an unchanged embedding to 0.01264. Its decoded future concepts had worse mean absolute error than simply keeping the current estimates (0.08209 vs 0.07852). Refining just the predictor reduced this to 0.07502, a 4.5% reduction against the unchanged estimates. Errors average eight values normalized by 40 for material and 100 for other concepts. This is a forecast improvement, not evidence of stronger move selection.",
        "",
        "## Interpretation",
        "",
        "Confirmations use balanced opening books drawn from validation games. The first 40 starts and remaining 60 form disjoint sets. Test 32 adds 200 starts disjoint by source game, eighth-ply position and final opening position. There is no score-based adjudication and the draw cap is 300 plies. Some tests reuse the same openings across experiments.",
        "",
        "Screens use a 240-ply draw cap and stop after eight consecutive reported advantages of at least nine pawns for the same side. A missing value disables score adjudication for that window.",
        "",
        "Elo is relative to the listed opponent at this budget. OpenBench estimates nominal intervals from five-bin opening-pair outcomes. No estimate is shown for samples with zero observed variation. Intervals do not adjust for multiple comparisons, training variance or the choice of openings. The S73 tests repeat training with a different random seed using the same data. Fixed node limits do not equalize CPU time.",
    ]
    return "\n".join(lines).replace("handcrafted", "rule-based") + "\n"


if __name__ == "__main__":
    Path("RESULTS.md").write_text(render(), encoding="utf8")
