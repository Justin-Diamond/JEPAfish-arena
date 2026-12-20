"""Train both evaluators and their forecast controls without storing a million games on the GPU."""

import argparse
import json
import math
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

import horizons
from refine import load
from train import DEVICE, dataset, relative_features, save_bin, train

ROOT = Path(__file__).resolve().parents[1]
SEED = 42


class Blocks:
    """Keep raw features in host memory. Build relative features for one mixed block at a time."""

    def __init__(self, cache, start=4, stop=2004, width=100):
        assert start >= 4 and start < stop
        self.description = dict(first_shard=start, end_exclusive=stop, shards_per_block=width,
                                shuffle_seed=SEED, shuffle="mixed shards, then blocks and starts per epoch")
        self.groups = []
        self.forecast = False
        self.nboards = 0
        self.nstarts = 0
        self.nmatched = 0
        self.nbytes = 0
        order = np.random.default_rng(SEED).permutation(np.arange(start, stop))
        # Files are independent whole games. A future index never crosses a block boundary.
        for offset in range(0, len(order), width):
            boards, labels, starts = [], [], []
            n = 0
            for number in order[offset:offset+width]:
                folder = ROOT if number < 600 else cache
                with np.load(folder / f"data/shard{number:03}.npz") as d:
                    x, y, idx = d["x"], d["y"], d["valid"]
                assert x.shape == (len(y), 32) and y.shape[1] == 10
                assert x.dtype == np.int16 and y.dtype == np.float32
                assert idx[0] >= 0 and idx[-1]+4 < len(x) and (idx[1:] > idx[:-1]).all()
                boards.append(x)
                labels.append(y)
                starts.append(idx + n)
                n += len(x)
            x, y, ids = (np.concatenate(v) for v in (boards, labels, starts))
            longer = ids[:-4][ids[4:] == ids[:-4]+4]
            assert longer[-1]+8 < n
            self.groups.append((x, y, ids, longer))
            self.nstarts += len(ids)
            self.nmatched += len(longer)
            self.nboards += len(x)
            self.nbytes += sum(a.nbytes for a in self.groups[-1])
            print(f"Block {len(self.groups)} · {self.nstarts:,} positions loaded", flush=True)
        print("Training starts", self.nstarts, "forecast starts", self.nmatched,
              "host bytes", self.nbytes, flush=True)

    @property
    def count(self):
        return self.nmatched if self.forecast else self.nstarts

    def steps(self, batch):
        return sum(math.ceil(len(group[3 if self.forecast else 2]) / batch) for group in self.groups)

    def batches(self, epoch, size):
        # A separate seed keeps the data order matched across objectives and horizons.
        for number in np.random.default_rng(SEED + epoch).permutation(len(self.groups)):
            raw_x, raw_y, short, long = self.groups[number]
            starts = long if self.forecast else short
            shape = len(raw_x)
            x = torch.empty((shape, 2, 32), device=DEVICE, dtype=torch.int16)
            y = torch.empty((shape, 9), device=DEVICE, dtype=torch.float32)
            for lo in range(0, shape, 262144):
                sl = slice(lo, lo+262144)
                features = torch.from_numpy(raw_x[sl]).to(DEVICE)
                labels = torch.from_numpy(raw_y[sl]).to(DEVICE, copy=True)
                x[sl], y[sl], _ = relative_features(features, labels, torch.empty(0, device=DEVICE))
                del features, labels
            g = torch.Generator(device=DEVICE).manual_seed(SEED + epoch * len(self.groups) + int(number))
            indices = torch.from_numpy(starts).to(DEVICE, dtype=torch.long)
            ids = indices[torch.randperm(len(indices), generator=g, device=DEVICE)]
            for part in ids.split(size):
                yield x, y, part
            del x, y, indices, ids


def predictors(data, prefix):
    data.forecast = True
    model = load(prefix + "jepa").requires_grad_(False)
    valid = horizons.matched(dataset(0, 4))
    metrics = {}
    heads = []
    for h in (4, 6, 8):
        horizons.fit(model, data, h)
        metrics[h] = horizons.evaluate(model, valid, h)
        target = Path(f"models/{prefix}horizon{h}.pred")
        save_bin(target, model.predictor.parameters())
        heads.append(target.read_bytes())
        print("Forecast", h, metrics[h]["normalized_concept_mae"], flush=True)
    meta = dict(source=prefix+"jepa", device=DEVICE, seed=SEED, fresh_predictor=True,
                frozen_encoder_and_readouts=True, learning_rates=horizons.RATES, batch=horizons.BATCH,
                training_positions=data.count, validation_positions=len(valid[2]), streaming=data.description,
                horizons=metrics, concept_mae_scales=dict(zip(horizons.CONCEPTS, horizons.SCALES)))
    Path(f"models/{prefix}horizons.json").write_text(json.dumps(meta, indent=2, allow_nan=False)+"\n", encoding="utf8")
    net = Path(f"models/{prefix}jepa.nnue").read_bytes()
    assert len(net) == 201481*4 and all(len(head) == 66112*4 for head in heads)
    # Use the standard UCI filename so all three heads are recognized by existing builds.
    folder = Path("models") if prefix == "million-" else Path("models") / prefix.rstrip("-")
    folder.mkdir(exist_ok=True)
    (folder / "JEPAfish-v1.nnue.pred").write_bytes(b"".join(heads))
    (folder / "JEPAfish-v1.nnue").write_bytes(net)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT)
    parser.add_argument("--stage", choices=["all", "evaluators", "baseline", "jepa", "heads"], default="all")
    parser.add_argument("--smoke", action="store_true", help="Two small blocks, one epoch, ignored scratch outputs")
    opts = parser.parse_args()
    began = time.monotonic()
    data = Blocks(opts.cache, stop=8 if opts.smoke else 2004, width=2 if opts.smoke else 100)
    prefix = "../runs/smoke-" if opts.smoke else "million-"
    if opts.stage != "heads":
        kinds = ["baseline", "jepa"] if opts.stage in ("all", "evaluators") else [opts.stage]
        args = SimpleNamespace(models=kinds, epochs=1 if opts.smoke else 10, match_jepa_rng=True,
                               best=True, weight=4., seed=SEED, batch=8192,
                               prefix=prefix, shards=data.description["end_exclusive"])
        train(args, data)
    if opts.stage in ("heads", "all"):
        predictors(data, prefix)
    print("Completed", opts.stage, round(time.monotonic()-began, 2), "seconds")
