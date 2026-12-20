"""Independent 50k steps for the live JEPAfish evaluator. The final model stays read-only."""
import argparse
import copy
import gc
import json
import os
from pathlib import Path
import time

import torch
import dozen_million as train
from million import ROOT

SERIES = ROOT / "runs/flagship-curve"
REFERENCE = ROOT / "models/dozen-million"
PUBLIC = ROOT / "public/study-data/flagship-curve.json"
original_write = train.write


def write(path, value):
    for attempt in range(100):
        try:
            return original_write(path, value)
        except PermissionError:
            if attempt == 99:
                raise
            time.sleep(.12)


def reference():
    config = json.loads((REFERENCE / "config.json").read_bytes())
    assert config["size"] == 384 and config["epochs"] == 10 and config["batch"] == 8192
    for k, h in config["source_hashes"].items():
        assert train.digest(ROOT / "training" / (k + ".py")) == h, k
    assert [train.digest(ROOT/f"data/shard{i:03}.npz") for i in range(4)] == config["validation_hashes"]
    return config


def subset(full, n):
    # Whole 100-shard blocks from the *same* seeded permutation as the
    # published model. Copy metadata, share only immutable raw data.
    data = copy.copy(full)
    data.groups = full.groups[:n]
    data.inputs = full.inputs[:n]
    data.nboards = sum(len(g[0]) for g in data.groups)
    data.nstarts = sum(len(g[2]) for g in data.groups)
    data.nmatched = sum(len(g[3]) for g in data.groups)
    data.nbytes = sum(a.nbytes for g in data.groups for a in g)
    assert data.nboards - data.nstarts == n * 50000 * 4
    data.description = dict(full.description, end_exclusive=4+n*100, permutation_end_exclusive=2004,
                            selection="First n complete blocks after shuffling all 2,000 shards")
    data.totals = {}
    return data


def point(folder, n, reference_config):
    cfg = json.loads((folder/"config.json").read_bytes())
    assert cfg == dict(reference_config, train_hashes=reference_config["train_hashes"][:n])
    meta = json.loads((folder/"dozen.json").read_bytes())
    assert meta["training_games"] == n * 50000 and meta["validation_positions"] == 106199
    assert meta["trainable_evaluator_parameters"] == 148033 and meta["training_only_predictor_parameters"] == 49600
    assert meta["horizon"] == 4 and meta["explicit_per_side"] == 12 and meta["epochs"] == 10
    assert meta["initial_sha256"] == cfg["initial_sha256"] and len(meta["history"]) == 10
    assert meta["selected_epoch"] == min(meta["history"], key=lambda r:r["metrics"]["sigmoid_mse"])["epoch"]
    for suffix, key in ((".nnue","sha256"), (".predictor","predictor_sha256")):
        assert train.digest(folder / ("dozen" + suffix)) == meta[key]
    if n == 20:
        assert meta["sha256"] == train.digest(ROOT/"public/engine/JEPAfish-384.nnue")
        assert meta["predictor_sha256"] == train.digest(ROOT/"public/engine/JEPAfish-live.pred")
    return dict(games=n*50000, positions=meta["training_positions"], epoch=meta["selected_epoch"],
                updates=meta["history"][-1]["step"], maePawns=meta["metrics"]["mae_pawns"],
                sigmoidMse=meta["metrics"]["sigmoid_mse"], embeddingMse=meta["metrics"]["predicted_latent_mse"],
                copyMse=meta["metrics"]["copy_latent_mse"], sha256=meta["sha256"],
                predictorSha256=meta["predictor_sha256"])


def publish(config, endpoint):
    rows = []
    for n in range(1,20):
        folder = SERIES / f"{50*n:03}k"
        if (folder/"dozen.json").exists():
            rows.append(point(folder, n, config))
    output = dict(model="JEPAfish", seed=42, epochs=10, batch=8192, parameters=197633,
                  validationGames=2000, validationPositions=106199, complete=len(rows)==19,
                  validationHashes=config["validation_hashes"], blocks=config["train_hashes"],
                  method="Each size starts from the same seed and uses the first k shuffled 50,000-game blocks. "
                         "Lowest validation sigmoid MSE selects an epoch. The value head is then measured at full "
                         "precision before blending or search. The 1M endpoint is the existing released model.",
                  points=rows+[endpoint])
    write(PUBLIC, output)
    return output


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    opts = cli.parse_args()
    os.chdir(ROOT)
    torch.set_num_threads(2)
    train.write = write
    config = reference()
    endpoint = point(REFERENCE, 20, config)
    assert train.DEVICE == config["device"]
    SERIES.mkdir(exist_ok=True, parents=True)
    seen = publish(config, endpoint)
    if seen["complete"]:
        print("All points verified")
        return
    start = time.monotonic()
    valid = train.dataset(0,4)
    assert len(valid[2]) == 106199
    full = train.Corpus(opts.cache,opts.cache/"dozen-labels-v1",False)
    assert full.inputs == config["train_hashes"]
    for n in range(1,20):
        folder = SERIES / f"{50*n:03}k"
        folder.mkdir(exist_ok=True)
        if (folder/"dozen.json").exists():
            continue
        data = subset(full,n)
        print("BEGIN", n*50000, "games", time.ctime(), flush=True)
        meta = train.run(folder, data, valid, 384, 10, resume=True)
        meta["kind"] = "flagship-curve"
        write(folder/"dozen.json",meta)
        out = publish(config,endpoint)
        print("FINISHED",n*50000,"games",meta["metrics"]["mae_pawns"],"elapsed",time.monotonic()-start,flush=True)
        del data
        gc.collect()
        torch.cuda.empty_cache()
    assert out["complete"] and len(out["points"]) == 20


if __name__ == "__main__":
    main()
