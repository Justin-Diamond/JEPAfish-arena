"""Train the 1,040-activation twin of the million-game JEPAfish 384.

Use the same --cache root as dozen_million.py. --resume starts at the latest
completed epoch. --smoke trains only temporary two-block models and checks a
restart, label-cache reuse, and the native engine against the exported model.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

import torch

import dozen_million as trainer
from dozen_million import (ROOT, BATCH, SEED, DEVICE, Corpus, Checkpoint, make, slots,
                           dataset, fit, evaluate, assess, digest, save_bin)

DEST = ROOT/"models/large384-million"
REFERENCE = ROOT/"models/named/dozen384.nnue"
WIDTH, SIZE, EPOCHS = 520, 1040, 10
SOURCES = ("dozen_million","dozen","dozen_width","train","scale","million","extra_labels","named10")
WRITE = trainer.write


def retry(fn,*args):
    for attempt in range(100):
        try:
            return fn(*args)
        except PermissionError:
            if attempt==99:
                raise
            time.sleep(.1)


def write(path,value):
    # This also covers the shared Corpus and Checkpoint progress updates.
    retry(WRITE,path,value)


def run(folder,data,valid,epochs,resume=False):
    reference = json.loads(REFERENCE.with_suffix(".json").read_bytes())
    assert digest(REFERENCE)==reference["sha256"]
    model,initial = make(WIDTH)
    learned = sum(p.numel() for p in (*model.encoder.parameters(), *model.head.parameters()))
    temporal = sum(p.numel() for p in model.predictor.parameters())
    stored = sum(p.numel() for p in (*model.encoder.parameters(), *model.head.rows()))
    assert (learned,stored,temporal)==(400921,409249,134224)
    assert slots(WIDTH)[:8]==[516,1036,517,1037,518,1038,519,1039]
    model.to(DEVICE)
    config = dict(epochs=epochs,batch=BATCH,seed=SEED,device=DEVICE,train_hashes=data.inputs,
                  validation_hashes=[digest(ROOT/f"data/shard{i:03}.npz") for i in range(4)],
                  source_hashes={n:digest(ROOT/"training"/(n+".py")) for n in SOURCES})
    paired = trainer.DEST/"config.json"
    if epochs==EPOCHS and paired.is_file():
        ref = json.loads(paired.read_bytes())
        different = [k for k in config if config[k]!=ref.get(k)]
        if different:
            raise ValueError(f"Large and 384 training settings differ in {different}")
    config.update(size=SIZE,initial_sha256=initial,trainer_sha256=digest(Path(__file__)))
    manifest = folder/"config.json"
    if resume and manifest.is_file():
        if json.loads(manifest.read_bytes())!=config:
            raise ValueError("Resume settings, source or data differ")
    else:
        write(manifest,config)
    checkpoints = sorted(folder.glob("epoch-*.pt"))
    cp = Checkpoint(folder,data,config,checkpoints[-1] if resume and checkpoints else None)
    args = SimpleNamespace(batch=BATCH,weight=4.,best=True,match_jepa_rng=True,
                           extra_full=True,extra_targets=data,epoch_checkpoint=cp)
    started = time.monotonic()
    selected = fit(model,data,valid,"jepa",args,epochs)
    torch.set_float32_matmul_precision("highest")
    metrics = evaluate(model,valid,True)
    terms = assess(model,valid,data.baseline(),slots(WIDTH))
    assert [i for t in terms.values() for i in t["indices"]]==slots(WIDTH)
    net = folder/"large.nnue"
    predictor = folder/"large.predictor"
    retry(save_bin,net,[*model.encoder.parameters(),*model.head.rows()])
    retry(save_bin,predictor,list(model.predictor.parameters()))
    assert net.stat().st_size==4*stored and predictor.stat().st_size==4*temporal
    meta = dict(kind="large384-million" if epochs==EPOCHS else "large384-smoke",
                size=SIZE,width_per_side=WIDTH,explicit_per_side=12,general_joint_per_side=WIDTH-12,
                unlabeled_per_side=0,trainable_evaluator_parameters=learned,evaluator_parameters=stored,
                training_only_predictor_parameters=temporal,mode="jepa",concept_supervision=True,
                concept_outputs_valid=True,horizon=4,mask_fraction=.12,temporal_weight=4.,ema_update=.025,
                batch=BATCH,epochs=epochs,seed=SEED,training_games=(data.description["end_exclusive"]-4)*500,
                training_positions=data.count,training_boards=data.nboards,validation_positions=len(valid[2]),
                validation_games=2000,streaming=data.description,device=DEVICE,initial_sha256=initial,
                metrics=metrics,selected_epoch=selected["selected_epoch"],selection="lowest validation sigmoid_mse",
                selected_metrics=selected,history=cp.history,named_terms=terms,
                definitions=reference["definitions"],notes=reference["notes"],
                sha256=digest(net),predictor_sha256=digest(predictor),elapsed_s=round(time.monotonic()-started,2))
    write(net.with_suffix(".json"),meta)
    write(data.log,dict(status="complete",epochs=epochs,size=SIZE,selected_epoch=selected["selected_epoch"],
                        metrics=metrics))
    print("Complete",net,"best",selected["selected_epoch"],"validation",metrics,flush=True)
    return meta


def smoke(valid):
    with tempfile.TemporaryDirectory(prefix="jepafish-1040-smoke-") as tmp:
        folder = Path(tmp)
        data = Corpus(ROOT,folder/"labels",True)
        a = run(folder,data,valid,2)
        assert len(data.groups)==2 and data.fresh==2 and data.reused==2
        replay = folder/"replay"
        replay.mkdir()
        for path in ("epoch-01.pt","config.json"):
            (replay/path).write_bytes((folder/path).read_bytes())
        b = run(replay,data,valid,2,True)
        assert a["sha256"]==b["sha256"] and a["predictor_sha256"]==b["predictor_sha256"]
        assert a["history"]==b["history"] and a["metrics"]==b["metrics"]
        assert a["selected_epoch"]==min(a["history"],key=lambda h:h["metrics"]["sigmoid_mse"])["epoch"]
        subprocess.run([sys.executable,"-B","engine/large384.py","--verify-only","--net",folder/"large.nnue"],
                       check=True,timeout=90)
        print("Matched restart and native smoke verified",data.count,"positions",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=ROOT)
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--resume",action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Verification requires assertions.")
    os.chdir(ROOT)
    trainer.write = write
    torch.set_num_threads(2)
    if args.smoke and DEVICE=="cuda":
        total = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(1.,1280*1024**2/total))
    valid = dataset(0,4)
    assert len(valid[2])==106199
    if args.smoke:
        return smoke(valid)
    if (DEST/"large.json").is_file():
        if args.resume:
            result = json.loads((DEST/"large.json").read_bytes())
            assert digest(DEST/"large.nnue")==result["sha256"]
            assert digest(DEST/"large.predictor")==result["predictor_sha256"]
            print("Already complete",DEST)
            return
        raise FileExistsError(DEST/"large.json")
    if not args.resume and ((DEST/"config.json").exists() or any(DEST.glob("epoch-*.pt"))):
        raise FileExistsError("Previous large run detected. Use --resume to continue.")
    if not (args.cache/"data/shard2003.npz").exists():
        raise FileNotFoundError("Expected --cache root with data/shard2003.npz")
    DEST.mkdir(exist_ok=True)
    write(DEST/"progress.json",dict(status="loading",size=SIZE,epochs=EPOCHS))
    data = Corpus(args.cache,args.cache/"dozen-labels-v1",False)
    run(DEST,data,valid,EPOCHS,args.resume)


if __name__=="__main__":
    main()
