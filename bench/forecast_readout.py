"""Validate the optional +4 forecast readout on held-out real continuations."""
import argparse
import json
import os
from pathlib import Path

for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"

import numpy as np
from flagship_mae import digest, static_scores

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "public"
OUT = WEB / "study-data/forecast-readout.json"


def evaluate():
    study = json.loads((WEB / "study-data/flagship-curve.json").read_bytes())
    endpoint = study["points"][-1]
    nf, pf = WEB / "engine/JEPAfish-384.nnue", WEB / "engine/JEPAfish-live.pred"
    assert digest(nf) == endpoint["sha256"] and digest(pf) == endpoint["predictorSha256"]
    net, pred = [np.fromfile(f, dtype="<f4") for f in (nf, pf)]
    rows = net[:769*192].reshape(769,192).copy()
    bias = rows[-1].copy()
    rows[-1] = 0
    v = net[769*192:771*192]
    w1, b1, w2, b2 = np.split(pred, [384*64, 385*64, 769*64])
    w1, w2 = w1.reshape(64,384), w2.reshape(384,64)

    def encode(ids, side):
        inv = np.where(ids == 768, 768, ((ids + 384) % 768) ^ 56)
        a = np.clip(rows[ids].sum(1) + bias, 0, 1)
        b = np.clip(rows[inv].sum(1) + bias, 0, 1)
        return np.where(side[:,None], np.hstack([b,a]), np.hstack([a,b]))

    def score(x):
        return static_scores(x @ v + net[-9], 0)[0] / 100

    errors = []
    for n, sha in enumerate(study["validationHashes"]):
        path = ROOT / f"data/shard{n:03}.npz"
        assert digest(path) == sha
        with np.load(path) as shard:
            x, y, valid = shard["x"], shard["y"], shard["valid"]
        assert np.all(y[valid,9] == y[valid+4,9])
        for i in range(0,len(valid),1024):
            ix = valid[i:i+1024]
            side = y[ix,9].astype(bool)
            now = encode(x[ix],side)
            later = encode(x[ix+4],side)
            projected = np.clip(now + np.maximum(0, now @ w1.T + b1) @ w2.T + b2,0,1)
            target = np.clip(y[ix+4,0],-14,14) * np.where(side,-1.,1.)
            old, new, actual = map(score,(now,projected,later))
            errors.append(np.column_stack([abs(old-target), abs(new-target), abs(old-actual), abs(new-actual),
                np.mean((now-later)**2,1), np.mean((projected-later)**2,1)]))
    data = np.vstack(errors)
    assert len(data) == study["validationPositions"] == 106199
    assert np.allclose(data.mean(0)[-2:], [endpoint["copyMse"],endpoint["embeddingMse"]],atol=1e-7)
    metrics = dict(zip(["copyToAnnotation", "forecastToAnnotation", "copyToHead", "forecastToHead",
                        "copyEmbeddingMse", "forecastEmbeddingMse"], data.mean(0).round(7).tolist()))
    return dict(positions=len(data), games=study["validationGames"], horizon=4, metrics=metrics,
        sha256=[digest(nf),digest(pf)], method="Mean absolute errors in pawns against the annotated position "
        "four plies later (targets clipped to ±14), or against the same learned head run on that board. "
        "Copy carries the current learned value forward. No search, future rules or blended score is used. "
        "These are descriptive validation measurements. Overlapping positions are correlated.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    result = evaluate()
    if cli.parse_args().check:
        assert json.loads(OUT.read_bytes()) == result
    else:
        OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(result["metrics"])
