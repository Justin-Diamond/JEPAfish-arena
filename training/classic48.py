"""Give the matched 48k JEPA 512 evaluator classic JEPAfish's live 4/6/8-ply forecasts."""
import json
from pathlib import Path
import shutil
import torch
from scale_ablation import restore
from scale import ROOT, dataset, digest, save_bin
import horizons

OUT=ROOT/"models/classic48"


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    net=ROOT/"models/scale/small-jepa.nnue"
    with torch.no_grad():
        model,meta=restore("small-jepa")
    assert meta["training_games"]==48000 and meta["epochs"]==7
    train=horizons.matched(dataset(4,100))
    valid=horizons.matched(dataset(0,4))
    info=dict(evaluator=meta,forecast_train=len(train[2]),forecast_validation=len(valid[2]),
              rates=horizons.RATES,batch=horizons.BATCH,seed=horizons.SEED,horizons={})
    heads=[]
    for h in (4,6,8):
        horizons.fit(model,train,h)
        info["horizons"][h]=horizons.evaluate(model,valid,h)
        target=OUT/f"forecast{h}.bin"
        save_bin(target,model.predictor.parameters())
        assert target.stat().st_size==66112*4
        heads.append(target.read_bytes())
    name=OUT/"JEPAfish-v1.nnue"
    save_bin(name,[*model.encoder.parameters(),*model.head.parameters()])
    assert digest(name)==digest(net)
    (OUT/"JEPAfish-v1.nnue.pred").write_bytes(b"".join(heads))
    shutil.copyfile(ROOT/"release/JEPAfish-v1/JEPAfish-v1.exe",OUT/"JEPAfish-v1.exe")
    info["sha256"]={p.name:digest(p) for p in sorted(OUT.glob("JEPAfish-v1.*"))}
    (OUT/"classic48.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n")
    print("Matched classic is ready",info["sha256"],flush=True)


if __name__=="__main__":
    main()
