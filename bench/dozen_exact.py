"""Replace named activations with exact labels, then probe the disagreement."""
import argparse
import json
import os
from pathlib import Path
import sys

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "2"
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"training"))
from dozen import OUT, DEVICE, NAMES, Scaled, auxiliary, dataset, digest
from dozen_width import slots

RESULT = ROOT/"runs/single/dozen_exact.json"
SEED, DRAWS = 52012, 5000
SPECIAL = {"doubled": ("doubled",), "exposed": ("exposed",),
           "doubled_and_exposed": ("doubled","exposed"), "all_twelve": NAMES}


def columns(keys):
    return [2*NAMES.index(k)+j for k in keys for j in (0,1)]


def load(path, size):
    meta = json.loads(path.with_suffix(".json").read_bytes())
    assert digest(path) == meta["sha256"]
    assert meta["width_per_side"]*2 == size
    indices = slots(size//2)
    assert indices == [i for k in NAMES for i in meta["named_terms"][k]["indices"]]
    model = Scaled(size//2).eval().requires_grad_(False).to(DEVICE)
    data = torch.from_numpy(np.fromfile(path,dtype="<f4"))
    offset = 0
    for p in [*model.encoder.parameters(), *model.head.parameters()]:
        p.copy_(data[offset:offset+p.numel()].view_as(p))
        offset += p.numel()
    assert offset == len(data) == meta["evaluator_parameters"]
    return model, meta, indices


def batch(model,x,y,ids):
    aux, _ = auxiliary(x[ids])
    labels = torch.cat((y[ids,1:],aux), dim=1).double()
    z = torch.cat([model.encoder(x[i]) for i in ids.split(4096)]).double()
    return z, labels, y[ids,0].double()*100


def design(z,exact,target,indices,general):
    # The final column is the annotation. All remaining columns are board inputs.
    return torch.cat((torch.ones_like(exact[:,:1]), z[:,general], exact,
                      z[:,indices]-exact, target[:,None]), dim=1)


def train_gram(model,indices,general):
    # Stream FP64 cross-products so the full design never lives in RAM.
    n = len(general)+2*len(indices)+2
    gram = torch.zeros((n,n), device=DEVICE, dtype=torch.float64)
    for shard in range(4,100,8):
        x,y,ids = dataset(shard,shard+8)
        for b in ids.split(32768):
            a = design(*batch(model,x,y,b),indices,general)
            gram.addmm_(a.T,a)
        print("Training cross-products through shard",shard+7,flush=True)
    assert gram[0,0].item() == 2583267
    return gram.cpu().numpy()


def bootstrap(ids):
    starts = np.r_[0, np.flatnonzero(np.diff(ids)>1)+1]
    assert len(starts) == 2000
    n = len(starts)
    rng = np.random.default_rng(SEED)
    draws = rng.integers(n,size=(DRAWS,n),dtype=np.int32)
    weights = np.stack([np.bincount(d,minlength=n) for d in draws]).astype(float)
    counts = np.diff(np.r_[starts,len(ids)])
    weights /= (weights @ counts)[:,None]
    return lambda delta: np.quantile(weights @ np.add.reduceat(delta,starts,axis=0),
                                     [.025,.975],axis=0)


@torch.no_grad()
def main(size=520):
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    path = OUT if size == 520 else OUT.with_name(f"dozen{size}.nnue")
    result = RESULT.with_name(path.stem+"_exact.json")
    model,meta,indices = load(path,size)
    unnamed = [i for i in range(size) if i not in indices]
    assert len(unnamed) == size-24 and len(indices) == 24
    x,y,ids = dataset(0,4)
    assert len(ids) == meta["validation_positions"] == 106199
    z, exact, target = batch(model,x,y,ids)
    valid = design(z,exact,target,indices,unnamed).cpu().numpy()
    z, exact, target = [a.cpu().numpy() for a in (z,exact,target)]
    ci = bootstrap(ids.cpu().numpy())
    w = model.head.weight[0].cpu().numpy().astype(float)*100
    bias = float(model.head.bias[0])*100
    intact = z @ w + bias
    metrics = ("mae_cp","mse_cp2","sigmoid_mse")
    def errors(score):
        e = score-target
        p = lambda a: 1/(1+np.exp(-a/200))
        return np.column_stack((abs(e),e**2,(p(score)-p(target))**2))
    def compare(score, ref=None):
        err = errors(score)
        row = dict(zip(metrics,err.mean(0).tolist()))
        if ref is not None:
            delta = err-errors(ref)
            row.update(mean_abs_shift_cp=float(np.mean(abs(score-ref))),
                       change=dict(zip(metrics,delta.mean(0).tolist())),
                       change_95=dict(zip(metrics,ci(delta).T.tolist())))
        return row
    original = compare(intact)
    assert abs(original["mae_cp"]-meta["metrics"]["mae_pawns"]*100)<.001
    assert abs(original["sigmoid_mse"]-meta["metrics"]["sigmoid_mse"])<1e-6
    print("Intact",original,flush=True)

    frozen = {}
    groups = {**{k:(k,) for k in NAMES},**SPECIAL,"all_twelve_capped":NAMES}
    for name, keys in groups.items():
        cols = columns(keys)
        take = [indices[i] for i in cols]
        values = exact[:,cols]
        if name == "all_twelve_capped":
            values = np.clip(values,0,1)
        shift = (values-z[:,take]) @ w[take]
        check = z[:512].copy()
        check[:,take] = values[:512]
        np.testing.assert_allclose(check@w+bias,intact[:512]+shift[:512],atol=1e-8)
        r = frozen[name] = compare(intact+shift,intact)
        r.update(indices=take)
        print(name,round(r["mean_abs_shift_cp"],4),round(r["change"]["mae_cp"],5),
              np.round(r["change_95"]["mae_cp"],5),flush=True)

    gram = train_gram(model,indices,unnamed)
    eye = np.eye(len(gram)-1)
    first_label = len(unnamed)+1
    first_difference = first_label+len(indices)
    def refit(general, residual=(), learned=False):
        # Learnt named channels equal the exact labels plus their residuals.
        prefix = eye[:first_label] if general else eye[:1]
        labels = eye[first_label:first_difference]
        differences = eye[first_difference:]
        if learned:
            labels = labels+differences
        basis = np.vstack((prefix,labels,differences[columns(residual)]))
        lhs = basis @ gram[:-1,:-1] @ basis.T
        rhs = basis @ gram[:-1,-1]
        coef,_,rank,_ = np.linalg.lstsq(lhs,rhs,rcond=1e-12)
        return valid[:,:-1] @ (basis.T @ coef), int(rank)

    probes = {}
    for general,label in [(True,f"with_{len(unnamed)}_general"),(False,"named_only")]:
        baseline, rank = refit(general)
        rows = probes[label] = {"exact":dict(compare(baseline),rank=rank)}
        for k,keys in [("learned_only",()),*SPECIAL.items()]:
            pred, rank = refit(general,keys,learned=k=="learned_only")
            r = rows[k] = dict(compare(pred,baseline),rank=rank)
            print(label,k,r["change"]["mse_cp2"],r["change_95"]["mse_cp2"],flush=True)

    report = dict(model_sha256=meta["sha256"], analysis_sha256=digest(Path(__file__)),
        training=dict(shards=[4,99],games=48000,positions=int(gram[0,0])),
        validation=dict(shards=[0,3],games=2000,positions=len(ids)),
        method=f"All results use the frozen dozen {size} encoder. Compare mover-relative neural score "
            "before rounding, rules or search to annotations capped at ±1400 cp. MSE in cp squared. "
            "Sigmoid MSE compares logistic(score/200) to logistic(annotation/200). "
            "Changes are variant minus reference. Negative loss changes favor the variant.",
        frozen_method="Replace both sides of each named pair with the exact normalized training targets "
            "and leave the original value head untouched. Doubled and exposed use min(1, .25 + .12 × count). "
            "Material training labels can exceed one after promotions. all_twelve_capped clips to the "
            "activation range for sensitivity. Reference is the original neural score.",
        targets_above_one=int(np.sum(exact>1)),
        probe_method="Separate linear least squares with intercept fit only on training annotations via "
            f"FP64 cross-products. Reference exact uses 24 exact labels, optionally with all {len(unnamed)} general "
            "activations. learned_only substitutes learned activations for the exact labels. Other variants "
            "retain exact labels and add the specified learned minus exact activation differences. "
            "No engine weights are changed. Rank includes the intercept.",
        bootstrap=dict(seed=SEED,draws=DRAWS,unit="validation game",level=.95,
            method="Paired percentile. Resample games with replacement, then average over all their positions."),
        caveat="The validation split has been examined before. Intervals do not adjust for multiple comparisons. "
            "These tests measure value readout behavior and incremental linear signal, not training causality, "
            "future pawn probabilities, search performance or Elo.",
        original=original,frozen=frozen,refits=probes)
    result.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size",type=int,choices=(384,520),default=520)
    main(parser.parse_args().size)
