"""Measure incremental linear information in exact concept labels on held-out games."""
import json
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "training"))
from named10 import KEYS, EXTRA, labels, dataset

NAMES = KEYS + EXTRA


@torch.no_grad()
def rows(start, stop):
    x, y, ids = dataset(start, stop)
    values = y[ids]
    # Intercept, 20 exact labels in mover/opponent pairs, score in pawns.
    a = torch.cat((torch.ones_like(values[:, :1]), values[:, 1:], labels(x[ids]), values[:, :1]), 1)
    return a.double().cpu().numpy()


def main():
    train = rows(4, 100)
    assert train.shape == (2583267, 22)
    gram = train.T @ train
    del train
    valid = rows(0, 4)
    assert valid.shape == (106199, 22)

    def mse(names):
        take = [0] + [2*i+j for i, name in enumerate(NAMES) if name in names for j in (1, 2)]
        coef = np.linalg.solve(gram[np.ix_(take, take)], gram[take, -1])
        return float(np.mean((valid[:, take] @ coef - valid[:, -1])**2))

    def gain(reduced, full):
        return dict(reduced_mse=reduced, full_mse=full, mse_saved=reduced-full,
                    pct_mse_saved=100*(reduced-full)/reduced,
                    rmse_saved_cp=100*(reduced**.5-full**.5))

    base, all_ten = mse(KEYS), mse(NAMES)
    drop = {name: gain(mse(set(NAMES)-{name}), all_ten) for name in NAMES}
    add = {name: gain(base, mse(KEYS+(name,))) for name in EXTRA}
    space, activity = valid[:, 3:5], valid[:, 5:7]

    def corr(x, y):
        return float(np.corrcoef(x.ravel(), y.ravel())[0, 1])

    report = dict(
        method="Ordinary least squares with intercept and two columns per exact concept, mover then opponent. "
               "Refit each subset from FP64 training cross-products. Target is the mover-relative position "
               "annotation in pawns clipped to ±14. Each valid position has equal weight. MSE in pawns squared. "
               "Positive savings favor including the pair. Percentages use the smaller model as denominator.",
        caveat="Exact formula labels can carry information that a single learned neuron cannot reproduce. "
               "Correlated features can substitute for each other. These are descriptive linear contributions "
               "on previously used validation games, with no estimate of search strength or causal effects.",
        train=dict(shards=[4,99], games=48000, positions=int(gram[0,0])),
        validation=dict(shards=[0,3], games=2000, positions=len(valid)),
        original_four=KEYS, all_ten=NAMES, all_vs_four=gain(base,all_ten),
        drop_one_from_ten=drop, add_one_to_four=add,
        validation_space_activity_pearson=dict(
            pooled=corr(space, activity), mover=corr(space[:,0],activity[:,0]),
            opponent=corr(space[:,1],activity[:,1]), side_difference=corr(np.diff(space), np.diff(activity))))
    path = ROOT/"runs/single/signal.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")
    print(report["all_vs_four"], report["validation_space_activity_pearson"])
    for name in NAMES:
        print(name, round(drop[name]["mse_saved"], 6), round(drop[name]["pct_mse_saved"], 3),
              round(add[name]["mse_saved"],6) if name in add else "-",
              round(add[name]["pct_mse_saved"], 3) if name in add else "-")


if __name__ == "__main__":
    main()
