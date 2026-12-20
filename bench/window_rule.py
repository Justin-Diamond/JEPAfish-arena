"""Verify the published window-rule diagnostic with Python and NumPy.

Run python bench/window_rule.py to verify from the public rows alone.
Use --publish to rebuild those rows from the private search traces.
"""
import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "runs/super384/quality.json"
PUBLIC = ROOT / "public/study-data/window-rule.json"
SEED, DRAWS = 197, 10_000


def extract():
    rows = []
    for board in json.loads(SOURCE.read_bytes())["boards"]:
        runs = board["fixedDepth"]
        tuned = runs["tuned"]
        if tuned["depth"] != 5 or tuned["attempts"] or tuned["windowCp"]:
            raise ValueError("Expected a full-window search to depth five")
        cp = [tuned["trace"][str(d)]["cp"] for d in range(1, 6)]
        rows.append([board["source"], *cp, runs["super"]["driftMse"]])
    return rows


def analyze(rows):
    if len(rows) != 500 or len({r[0] for r in rows}) != 500:
        raise ValueError("Expected 500 distinct position IDs")
    data = np.array([r[1:] for r in rows], dtype=float)
    if data.shape != (500, 6) or not np.isfinite(data).all():
        raise ValueError("Missing or invalid score")
    swings = np.abs(np.diff(data[:, :5], axis=1))
    positive = swings[:, 2:].max(axis=1) >= 40

    def pairs(score):
        p, n = score[positive, None], score[None, ~positive]
        return (p > n) + 0.5 * (p == n)

    cheap, jepa = pairs(swings[:, :2].max(axis=1)), pairs(data[:, 5])
    matrices = [cheap, jepa, cheap - jepa]
    # Each draw resamples the same boards for both predictors.
    rng = np.random.default_rng(SEED)
    batches = []
    for start in range(0, DRAWS, 500):
        ids = rng.integers(len(rows), size=(min(500, DRAWS - start), len(rows)))
        w = np.array([np.bincount(r, minlength=len(rows)) for r in ids], float)
        a, b = w[:, positive], w[:, ~positive]
        counts = a.sum(axis=1) * b.sum(axis=1)
        batches.append([((a @ m) * b).sum(axis=1) / counts for m in matrices])
    ci = np.quantile(np.concatenate(batches, axis=1), [.025, .975], axis=1)
    return {
        "question": "Can a signal available before depth four rank positions by risk of a score swing?",
        "reference": "Full-window search scores in centipawns at depths 1 through 5.",
        "positive": "max(abs(cp4 - cp3), abs(cp5 - cp4)) >= 40",
        "cheap": "max(abs(cp2 - cp1), abs(cp3 - cp2))",
        "jepa": "Mean squared change from current to predicted four-ply representation.",
        "metric": "Area under the receiver operating characteristic curve. Half credit for ties.",
        "bootstrap": {"method": "Paired board resampling with replacement, percentile 95% intervals",
                      "generator": "NumPy default_rng", "seed": SEED, "draws": DRAWS},
        "boards": len(rows), "positives": int(positive.sum()), "negatives": int((~positive).sum()),
        "results": {key: {"estimate": round(float(m.mean()), 8), "interval95": bounds.round(8).tolist()}
                    for key, m, bounds in zip(["cheap", "jepa", "cheapMinusJepa"], matrices, ci.T)},
        "scope": "Exploratory ranking only. No speed, move quality or game outcome test.",
        "columns": ["positionId", "cp1", "cp2", "cp3", "cp4", "cp5", "driftMse"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    rows = extract() if args.publish else json.loads(PUBLIC.read_bytes())["rows"]
    result = analyze(rows)
    if args.publish:
        lines = ",\n".join("    " + json.dumps(r) for r in rows)
        text = json.dumps(result, indent=2)[:-2] + ',\n  "rows": [\n' + lines + "\n  ]\n}\n"
        PUBLIC.write_text(text, encoding="utf-8", newline="\n")
    if json.loads(PUBLIC.read_bytes()) != dict(result, rows=rows):
        raise ValueError("Published diagnostic disagrees with the recomputed result")
    print(result["boards"], "boards,", result["positives"], "positives,", result["results"])
