"""Recompute changes in validation error and paired Elo from the published data."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PAIRS = ROOT / "bench/training_pairs.json"
SIZES = (2583267, 7983808, 16054867, 54759348)
GAMES = (48000, 148000, 298000, 1000000)
PREFIXES = ("", "hq-", "large-", "million-")


def read(path):
    return json.loads(path.read_bytes())


def snapshot(ids):
    """Save paired outcomes, with columns ordered by size increase and training objective."""
    data = {}
    for i, num in enumerate(ids):
        m = read(ROOT / f"runs/match-{num}.json")
        cfg = m["config"]
        result = m["results"]
        family = ("jepa", "baseline")[i % 2]
        a, b = PREFIXES[i // 2 : i // 2 + 2]
        assert cfg["base_model"] == a + family + ".nnue"
        assert cfg["dev_model"] == b + family + ".nnue"
        assert cfg["dev_mode"] == cfg["base_mode"] == "heuristic"
        assert cfg["nodes"] == 8000 and cfg["max_plies"] == 300 and cfg["hash"] == 16
        assert cfg["no_adjudication"] and cfg["seed"] == 81 and cfg["book"] == "combined.txt"
        assert result["games"] == 400 and not result["error"]
        assert len(set(m["openings"])) == len(m["pairs"]) == 200
        assert data.setdefault("openings", m["openings"]) == [p["opening"] for p in m["pairs"]]
        sha = m["sha256"]
        for side in ("base", "dev"):
            path = ROOT / "models" / cfg[side + "_model"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == sha[side]
        data.setdefault("matches", []).append(dict(
            family=family, test=num, engine=sha["engine"], results=result,
            points=[p["dev_points"] for p in m["pairs"]]))
    PAIRS.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")


def summarize():
    saved = read(PAIRS)
    stats = []
    assert len(saved["matches"]) == 2 * (len(PREFIXES)-1)
    for i, prefix in enumerate(PREFIXES):
        row = {}
        for family in ("jepa", "baseline"):
            meta = read(ROOT / f"models/{prefix}{family}.json")
            assert meta["training_positions"] == SIZES[i] and meta["validation_positions"] == 106199
            assert meta["seed"] == 42 and meta["batch"] == (4096 if not i else 8192)
            assert meta["epochs"] == (7 if not i else 10)
            row[family] = meta["metrics"]
        stats.append(row)
    gains = []
    draws = np.random.default_rng(81).integers(200, size=(20000, 200))
    for i in range(0, len(saved["matches"]), 2):
        first, second = saved["matches"][i:i+2]
        assert first["engine"] == second["engine"]
        assert (first["family"], second["family"]) == ("jepa", "baseline")
        values = []
        for leg in (first, second):
            x = np.asarray(leg["points"])
            r = leg["results"]
            assert x.shape == (200, 2) and np.isin(x, (0, 0.5, 1)).all()
            assert [(x == k).sum() for k in (1, .5, 0)] == [r["wins"], r["draws"], r["losses"]]
            assert np.bincount((x.sum(axis=1)*2).astype(int), minlength=5).tolist() == r["penta"]
            p = x.mean()
            assert abs(400*np.log10(p/(1-p)) - r["openbench_elo_lower_point_upper"][1]) < .01
            p = x.mean(axis=1)[draws].mean(axis=1)
            values.append(400*np.log10(p/(1-p)))
        diff = np.quantile(values[0] - values[1], [.025, .975]).tolist()
        gains.append((first["results"], second["results"], diff))
    return stats, gains


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=int, nargs=6, metavar=("J1", "B1", "J2", "B2", "J3", "B3"))
    opts = parser.parse_args()
    if opts.export:
        snapshot(opts.export)
    stats, gains = summarize()
    for size, row in zip(SIZES, stats):
        for family, item in row.items():
            print(size, family, item["mae_pawns"], item["sigmoid_mse"])
    for j, b, diff in gains:
        print("Tests", j["id"], b["id"], "JEPA gain minus NNUE gain, paired 95% bounds", diff)
