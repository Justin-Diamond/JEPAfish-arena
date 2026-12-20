"""Diagnose constant channels on held-out starts using exported named10 weights."""
import json
import numpy as np
import torch
from named10 import (OUT, SLOTS, EXTRA_SLOTS, SCALES, KEYS, EXTRA, Scaled,
                     DEVICE, digest, dataset, labels)


@torch.no_grad()
def main():
    meta = json.loads(OUT.with_suffix(".json").read_bytes())
    assert digest(OUT) == meta["sha256"]
    model = Scaled(260).eval().to(DEVICE)
    raw = torch.from_numpy(np.fromfile(OUT,dtype="<f4"))
    offset = 0
    for p in [*model.encoder.parameters(), *model.head.parameters()]:
        p.copy_(raw[offset:offset+p.numel()].view_as(p))
        offset += p.numel()
    assert offset == len(raw)
    torch.set_float32_matmul_precision("highest")
    x,y,ids = dataset(0,4)
    t = torch.cat((y[ids,1:],labels(x[ids])),1).double()
    z = torch.cat([model.encoder(x[b])[:,SLOTS+EXTRA_SLOTS] for b in ids.split(4096)]).double()
    assert len(t) == len(z) == meta["validation_positions"]
    out = dict(sha256=meta["sha256"], positions=len(ids), side_readings=len(ids)*2,
               note="Pool both sides per concept. Rates are fractions. A null correlation means zero variation.",
               concepts={})
    for k,label in enumerate(KEYS+EXTRA):
        p = z[:,2*k:2*k+2].flatten()*SCALES[k]
        target = t[:,2*k:2*k+2].flatten()*SCALES[k]
        assert abs(float((p-target).abs().mean()) - meta["named_terms"][label]["mae"]) < 1e-4
        correlation = float(torch.corrcoef(torch.stack((p,target)))[0,1]) if p.std() and target.std() else None
        row = dict(predicted_zero=float((p==0).double().mean()),true_zero=float((target==0).double().mean()),
                   predicted_sd=float(p.std()),true_sd=float(target.std()),correlation=correlation,
                   predicted_mean=float(p.mean()),true_mean=float(target.mean()))
        out["concepts"][label] = row
        print(label, row["predicted_zero"], row["true_zero"], correlation)
    dest = OUT.parents[2]/"runs/named/named10-check.json"
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
