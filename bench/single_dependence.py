"""Hold named-712's predictive-only activations at training means. No retraining or judge."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from queue import SimpleQueue
from tempfile import TemporaryDirectory
import json
import sys

import chess
import numpy as np
import torch

from single_quality import ROOT, EXE, BASE_NODES, COUNT, search, start, OUT as SOURCE
sys.path.insert(0,str(ROOT/"training"))
from scale import DEVICE, Scaled, dataset, digest, save_bin
from scale_ablation import fit_sample, BATCH, FIT

NET=ROOT/"models/named/named712.nnue"
OUT=SOURCE.with_name("dependence.json")


@torch.no_grad()
def ablate(path):
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    meta=json.loads(NET.with_suffix(".json").read_bytes())
    assert digest(NET)==meta["sha256"] and meta["unlabeled_per_side"]==100
    model=Scaled(356,True).eval().requires_grad_(False)
    raw=torch.from_numpy(np.fromfile(NET,dtype="<f4"))
    params=[*model.encoder.parameters(),*model.head.parameters()]
    offset=0
    for p in params:
        p.copy_(raw[offset:offset+p.numel()].view_as(p))
        offset+=p.numel()
    assert offset==len(raw)==280181
    model.to(DEVICE)
    ids=torch.arange(712,device=DEVICE).view(2,356)[:,256:].flatten()
    assert len(ids)==200 and model.head.weight[1:,ids].count_nonzero()==0
    sample=fit_sample()[0]
    mu=torch.cat([model.encoder(x)[:,ids] for x in sample.split(BATCH)]).double().mean(0)
    x,y,ix=dataset(0,4)
    assert len(ix)==106199 and len(sample)==FIT
    target=y[ix,0].double()
    z=torch.cat([model.encoder(x[i]) for i in ix.split(BATCH)])
    old=model.head(z)
    shift=(model.head.weight[0,ids].double()@mu).item()
    model.head.bias[0].add_(shift)
    old_weights=model.head.weight[0,ids].clone()
    model.head.weight[0,ids]=0
    new=model.head(z)
    assert torch.equal(old[:,1:],new[:,1:])
    save_bin(path,params)
    changed=np.flatnonzero(raw.numpy()!=np.fromfile(path,dtype="<f4"))
    assert set(changed)<=set((769*356+ids).tolist()+[280181-9])
    reference=old[:,0].double()+((mu-z[:,ids].double())@old_weights.double())
    error=float(((new[:,0].double()-reference)*100).abs().max())
    assert error<.002,error
    orig,abl=old[:,0].double(),new[:,0].double()
    diff=(orig-abl).abs()*100
    scores=dict(validation_positions=len(ix),validation_games=2000,fit_positions=FIT,
                fit_method="100000 evenly spaced starts across training shards 4 to 99",
                original_mae_cp=float(100*(orig-target).abs().mean()),
                ablated_mae_cp=float(100*(abl-target).abs().mean()),
                mean_abs_shift_cp=float(diff.mean()),median_abs_shift_cp=float(diff.median()),
                fraction_at_least_10cp=float((diff>=10).double().mean()),
                intercept_shift_cp=shift*100,max_equivalence_error_cp=error,
                n_changed_floats=len(changed),fit_means=mu.tolist(),ablation_sha256=digest(path))
    assert abs(scores["original_mae_cp"]-100*meta["metrics"]["mae_pawns"])<.001
    print({k:v for k,v in scores.items() if k!="fit_means"},flush=True)
    return scores


def run():
    data=json.loads(SOURCE.read_bytes())
    checks={p.relative_to(ROOT).as_posix():digest(p) for p in (EXE,NET)}
    assert all(data["sha256"][k]==v for k,v in checks.items()) and len(data["boards"])==COUNT
    checks[SOURCE.relative_to(ROOT).as_posix()]=digest(SOURCE)
    with TemporaryDirectory() as tmp,ExitStack() as stack:
        path=Path(tmp)/"masked712.nnue"
        scores=ablate(path)
        workers=SimpleQueue()
        for _ in range(4):
            workers.put((start(stack,EXE,path,"tuned",16),start(stack,EXE,NET,"tuned",16)))
        def trial(pair):
            i,r=pair
            board=chess.Board(r["fen"])
            ctrl=r["players"]["off"]
            assert ctrl["move"]==r["players"]["named"]["move"] and ctrl["calls"]==0
            ab,full=workers.get()
            try:
                if i%25==0:
                    old=search(full,board,"off",BASE_NODES)
                    assert all(old[k]==ctrl[k] for k in ("move","nodes","depth"))
                new=search(ab,board,"off",BASE_NODES)
            finally:
                workers.put((ab,full))
            return dict(fen=r["fen"],source=r["source"],original=ctrl["move"],ablated=new["move"],
                        changed=new["move"]!=ctrl["move"],verified_native=i%25==0,
                        original_nodes=ctrl["nodes"],ablated_nodes=new["nodes"])
        with ThreadPoolExecutor(4) as pool:
            rows=list(pool.map(trial,enumerate(data["boards"])))
    assert all(digest(ROOT/k)==v for k,v in checks.items())
    changed=sum(r["changed"] for r in rows)
    result=dict(sha256=checks,script_sha256=digest(Path(__file__)),scores=scores,
                positions=len(rows),nodes_per_move=BASE_NODES,mode="tuned",
                changed=changed,changed_pct=100*changed/len(rows),
                native_control_checks=sum(r["verified_native"] for r in rows),
                note="Only value-row indices 256–355 and 612–711 and the value bias changed. The bias absorbs the original weights times the training means. Neural validation errors precede rule blending. Search uses the same 50/50 rule blend, no live forecasting. Changed moves measure dependence, not quality.",
                boards=rows)
    OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(changed,result["changed_pct"],result["native_control_checks"])


if __name__=="__main__":
    run()
