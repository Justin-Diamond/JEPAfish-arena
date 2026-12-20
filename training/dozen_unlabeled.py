"""384-activation JEPA control with value supervision and no concept supervision.

The eight extra wire-format report rows are fixed zeros. They are invalid as
concept estimates. Run from the project root with the same data as dozen_width.py.
"""
import hashlib
import json
import time
from types import SimpleNamespace

import numpy as np
import torch
from torch.nn import functional as F

from dozen_width import make
from scale import DEVICE, OrderedData, EPOCHS, SEED, ROOT, digest, evaluate, fit, save_bin
from train import relative_features

CONTROL = ROOT/"models/named/dozen384.nnue"
OUT = CONTROL.with_name("unlabeled384.nnue")
BATCH = 4096
MEMORY_LIMIT = 1024**3


def boards(begin, end, positions):
    """Copy only boards, annotations and side to move. Discard all concept columns."""
    # Four non-start rows per game, 500 games per shard. Assemble incrementally
    # to avoid retaining full mirrored copies and large CUDA indexing buffers.
    n = positions + 4*500*(end-begin)
    x = torch.empty((n,2,32),device=DEVICE,dtype=torch.int16)
    y = torch.empty((n,9),device=DEVICE,dtype=torch.float32)
    valid = torch.empty(positions,device=DEVICE,dtype=torch.long)
    j = k = 0
    for shard in range(begin,end):
        with np.load(ROOT/f"data/shard{shard:03d}.npz") as d:
            raw = d["y"][:,[0,9]]
            target = np.zeros((len(raw),10),dtype=np.float32)
            target[:,[0,9]] = raw
            a,b,ids = relative_features(*(torch.from_numpy(r).to(DEVICE)
                                          for r in (d["x"],target,d["valid"])))
        x[j:j+len(a)] = a
        y[j:j+len(a)] = b
        valid[k:k+len(ids)] = j+ids
        j += len(a)
        k += len(ids)
    assert j == n and k == positions and not torch.count_nonzero(y[:,1:])
    return x,y,valid


def disable_labels(model):
    # These selectors are nontrainable buffers. Zeroing them alongside the unused
    # target columns eliminates the loss and its gradient in the common trainer.
    model.head.selectors.zero_()
    model.head.offsets.zero_()
    del model.extra
    z = torch.linspace(0,1,2*384).reshape(2,384).requires_grad_()
    report = model.head(z)[:,1:]
    assert not report.count_nonzero()
    grad = torch.autograd.grad(report.square().mean(),z)[0]
    assert not grad.count_nonzero()
    # Even a linear dependency on these channels would appear in this check.
    assert not torch.autograd.grad(model.head(z)[:,1:].sum(),z)[0].count_nonzero()
    torch.testing.assert_close(model.head(z)[:,0], F.linear(z,model.head.weight,model.head.bias)[:,0])


def main():
    torch.set_num_threads(2)
    if DEVICE == "cuda":
        free,total = torch.cuda.mem_get_info()
        print("GPU free MiB",free//1024**2,flush=True)
        if free < MEMORY_LIMIT+640*1024**2:
            raise RuntimeError("Insufficient GPU headroom for the independent 48k run")
        torch.cuda.set_per_process_memory_fraction(MEMORY_LIMIT/total)
    assert not any(OUT.with_suffix(s).exists() for s in (".nnue",".predictor",".json"))
    control = json.loads(CONTROL.with_suffix(".json").read_bytes())
    assert control["sha256"] == digest(CONTROL)
    assert (SEED,EPOCHS,BATCH) == (control["seed"],control["epochs"],control["batch"])
    valid = boards(0,4,control["validation_positions"])
    train = OrderedData(boards(4,100,control["training_positions"]))
    model,initial = make(192)
    assert initial == control["initial_sha256"]
    disable_labels(model)
    assert sum(p.numel() for p in model.parameters()) == 148033+49600
    model.to(DEVICE)
    state = torch.cuda.get_rng_state() if DEVICE=="cuda" else torch.get_rng_state()
    args = SimpleNamespace(batch=BATCH,weight=4.,best=False,match_jepa_rng=True,extra_targets=None)
    print("Training. Trainer concept metrics are invalid zero placeholders.",flush=True)
    began = time.monotonic()
    fit(model,train,valid,"jepa",args,EPOCHS)
    torch.set_float32_matmul_precision("highest")
    measured = evaluate(model,valid,True)
    metrics = {k:measured[k] for k in ("mae_pawns","sigmoid_mse","copy_latent_mse","predicted_latent_mse")}
    assert all(v==0 for k,v in measured.items() if k not in metrics)
    weights,offsets = model.head.rows()
    assert not weights[1:].count_nonzero() and not offsets[1:].count_nonzero()
    pred = OUT.with_suffix(".predictor")
    save_bin(OUT,[*model.encoder.parameters(),weights,offsets])
    save_bin(pred,model.predictor.parameters())
    assert OUT.stat().st_size == 151113*4 and pred.stat().st_size == 49600*4
    meta = {k:control[k] for k in (
        "training_games","validation_games","training_positions","validation_positions","seed","batch",
        "epochs","width_per_side","evaluator_parameters","trainable_evaluator_parameters",
        "training_only_predictor_parameters","horizon","mask_fraction","temporal_weight")}
    meta.update(kind=OUT.stem,device=DEVICE,control_sha256=control["sha256"],
        initial_sha256=initial,sha256=digest(OUT),predictor_sha256=digest(pred),
        initial_mask_rng_sha256=hashlib.sha256(state.numpy().tobytes()).hexdigest(),
        general_joint_per_side=192,explicit_per_side=0,concept_supervision=False,
        concept_outputs_valid=False,named_terms={},metrics=metrics,
        notes="Matched initial trainable weights. The initial hash is measured before clearing the "
              "nontrainable selectors. Eight all-zero report rows are compatibility placeholders. "
              "All 384 activations are optimized only by supervised value and masked four-ply "
              "JEPA with the EMA encoder and variance penalty. No concept labels enter any loss.",
        optimizer="AdamW, weight decay 0.01, cosine learning rate 0.003 to 0.00025, gradient norm cap 5.",
        ema_update=.025,elapsed_s=round(time.monotonic()-began,2),
        max_reserved_mib=torch.cuda.max_memory_reserved()//1024**2 if DEVICE=="cuda" else None)
    OUT.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Ready",OUT,metrics,flush=True)


if __name__ == "__main__":
    main()
