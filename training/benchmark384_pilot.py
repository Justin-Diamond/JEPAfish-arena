"""Matched 48k-game supervised pilot of the twelve-concept 384 evaluator."""
import json
import time
from types import SimpleNamespace

import torch

from benchmark384 import REFERENCE, SIZE, write
from dozen import (DEVICE, GAIN, EPOCHS, SEED, OrderedData, dataset, auxiliary,
                   decode, assess, evaluate, fit, digest, save_bin)
from dozen_width import make, slots

DEST = REFERENCE.with_name("benchmark384.nnue")
BATCH = 4096
MAX_ALLOCATOR = 1280 * 1024**2


@torch.no_grad()
def prepare(reference):
    """Reassemble the original shard order without holding redundant GPU copies."""
    starts = reference["training_positions"]
    n = starts + 4*reference["training_games"]
    features = torch.empty((n,2,32),device=DEVICE,dtype=torch.int16)
    labels = torch.empty((n,9),device=DEVICE)
    indices = torch.empty(starts,device=DEVICE,dtype=torch.long)
    aux = torch.empty((n,16),device=DEVICE)
    totals = torch.zeros((1,24),dtype=torch.float64,device=DEVICE)
    count_total = torch.zeros((1,4),dtype=torch.float64,device=DEVICE)
    j = k = 0
    for i in range(4,100):
        x,y,ids = dataset(i,i+1)
        features[j:j+len(x)] = x
        labels[j:j+len(x)] = y
        indices[k:k+len(ids)] = j+ids
        a,counts = auxiliary(x)
        totals[:,:8] += y[ids,1:].sum(0,dtype=torch.float64)
        totals[:,8:] += a[ids].sum(0,dtype=torch.float64)
        count_total += counts[ids].sum(0,dtype=torch.float64)
        aux[j:j+len(x)] = a.mul_(GAIN)
        j += len(x)
        k += len(ids)
        del x,y,ids,a,counts
    assert j==n and k==starts
    means = decode(totals/k,count_total/k)[0]
    ref_means = torch.tensor([v for item in reference["named_terms"].values()
                              for v in item["training_mean"]],device=DEVICE,dtype=torch.float64)
    torch.testing.assert_close(means,ref_means,atol=1e-9,rtol=0)
    return OrderedData((features,labels,indices)),aux,means


def main():
    torch.set_num_threads(2)
    if DEVICE=="cuda":
        free,total = torch.cuda.mem_get_info()
        if free < MAX_ALLOCATOR+640*1024**2:
            raise RuntimeError("Insufficient GPU headroom for pilot")
        torch.cuda.set_per_process_memory_fraction(MAX_ALLOCATOR/total)
    assert not DEST.exists() and not DEST.with_suffix(".json").exists()
    ref = json.loads(REFERENCE.with_suffix(".json").read_bytes())
    assert ref["sha256"]==digest(REFERENCE)
    assert (SEED,EPOCHS,BATCH)==(ref["seed"],ref["epochs"],ref["batch"])
    valid = dataset(0,4)
    print("Preparing matched pilot targets",DEVICE,flush=True)
    train,aux,means = prepare(ref)
    assert (train.count,len(valid[2])) == (2583267,106199)
    model,initial = make(SIZE//2)
    assert initial==ref["initial_sha256"]
    del model.predictor
    model.to(DEVICE)
    assert sum(p.numel() for p in model.parameters())==ref["trainable_evaluator_parameters"]
    args = SimpleNamespace(batch=BATCH,weight=0.,best=False,match_jepa_rng=True,
                           extra_full=True,extra_targets=aux)
    started = time.monotonic()
    fit(model,train,valid,"baseline",args,EPOCHS)
    del args,train,aux
    torch.set_float32_matmul_precision("highest")
    metrics = evaluate(model,valid,False)
    named = assess(model,valid,means,slots(SIZE//2))
    assert len(named)==12
    assert all(row["indices"]==ref["named_terms"][k]["indices"] for k,row in named.items())
    save_bin(DEST,[*model.encoder.parameters(),*model.head.rows()])
    assert DEST.stat().st_size==4*ref["evaluator_parameters"]==604452
    meta = {k:ref[k] for k in ("training_games","validation_games","training_positions",
            "validation_positions","seed","batch","epochs","width_per_side","general_joint_per_side",
            "explicit_per_side","unlabeled_per_side","evaluator_parameters","trainable_evaluator_parameters",
            "definitions","notes")}
    meta.update(kind=DEST.stem,mode="baseline",size=SIZE,device=DEVICE,initial_sha256=initial,
                match_jepa_rng=True,concept_supervision=True,concept_outputs_valid=True,named_terms=named,
                selection="final epoch",control_sha256=ref["sha256"],sha256=digest(DEST),metrics=metrics,
                elapsed_s=round(time.monotonic()-started,2),
                max_reserved_mib=torch.cuda.max_memory_reserved()//1024**2 if DEVICE=="cuda" else None)
    write(DEST.with_suffix(".json"),meta)
    print("Ready",DEST,metrics,flush=True)


if __name__=="__main__":
    main()
