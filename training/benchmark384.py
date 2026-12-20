"""Train the supervised 384 Benchmark NNUE and the two blind controls.

Use --cache <the same root as dozen_million.py>. --all loads the corpus once
and runs the three arms sequentially. --all --resume skips finished arms.
--smoke runs two-block, two-epoch restart checks in a temporary directory.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

import torch
import dozen_million as trainer
from dozen_million import (ROOT, BATCH, SEED, DEVICE, Corpus, Checkpoint, make, slots,
                           dataset, fit, evaluate, assess, digest, save_bin)
from dozen_unlabeled import disable_labels

DEST = ROOT/"models/benchmark384-million"
ARMS = {"benchmark": DEST, "blind-jepa": ROOT/"models/blind-jepa384-million",
        "blind-benchmark": ROOT/"models/blind-benchmark384-million"}
REFERENCE = ROOT/"models/named/dozen384.nnue"
SIZE, EPOCHS = 384, 10
SOURCE = ("dozen_million","dozen","dozen_width","train","scale","million","extra_labels","named10")
WRITE = trainer.write


def write(path, value):
    """Retry short Windows sharing conflicts on atomic JSON updates."""
    for attempt in range(100):
        try:
            return WRITE(path,value)
        except PermissionError:
            if attempt == 99:
                raise
            time.sleep(.1)


class SharedCorpus(Corpus):
    """Reuse host arrays. All edits to labels occur on private block copies."""
    blind = False

    def reset(self, blind):
        self.blind = blind
        self.active = None
        self.totals = {}
        self.fresh = self.reused = 0

    def prepare(self,n,x,y):
        if not self.blind:
            return super().prepare(n,x,y)
        # Blocks.batches copies the labels, so the source arrays stay intact.
        # With all report selectors zero, the common trainer's concept term
        # is identically zero for every input. No auxiliary labels are loaded.
        y[:,1:].zero_()
        assert not torch.count_nonzero(y[:,1:])
        return None


def visible(metrics, blind):
    if not blind:
        return metrics
    allowed = {"mae_pawns","sigmoid_mse","copy_latent_mse","predicted_latent_mse","selected_epoch"}
    assert all(v==0 for k,v in metrics.items() if k not in allowed)
    return {k:v for k,v in metrics.items() if k in allowed}


class TwinCheckpoint(Checkpoint):
    """Do not publish zero placeholders as validation metrics."""
    def save(self,epoch,step,m,target,opt,metrics,best_model,best_stats):
        super().save(epoch,step,m,target,opt,visible(metrics,self.data.blind),
                     best_model,visible(best_stats,self.data.blind))


def run(folder, data, valid, arm, epochs, resume=False):
    blind = arm.startswith("blind-")
    predictive = arm=="blind-jepa"
    mode = "jepa" if predictive else "baseline"
    data.reset(blind)
    ref = json.loads(REFERENCE.with_suffix(".json").read_bytes())
    assert ref["sha256"] == digest(REFERENCE)
    model, initial = make(SIZE//2)
    assert initial == ref["initial_sha256"]
    if blind:
        disable_labels(model)
        x,y,ids = valid
        y = y.clone()
        y[:,1:].zero_()
        valid = x,y,ids
        print("Blind control. All trainer concept metrics are inert zero placeholders.",flush=True)
    # Both supervised fits draw matching masks without using them.
    if not predictive:
        del model.predictor
    model.to(DEVICE)
    learned = ref["trainable_evaluator_parameters"]
    temporal = ref["training_only_predictor_parameters"] if predictive else 0
    assert sum(p.numel() for p in model.parameters()) == learned+temporal
    config = dict(size=SIZE,epochs=epochs,batch=BATCH,seed=SEED,device=DEVICE,
                  train_hashes=data.inputs,initial_sha256=initial,
                  validation_hashes=[digest(ROOT/f"data/shard{i:03}.npz") for i in range(4)],
                  source_hashes={n:digest(ROOT/"training"/(n+".py")) for n in SOURCE})
    paired = trainer.DEST/"config.json"
    if epochs == EPOCHS and paired.is_file():
        reference = json.loads(paired.read_bytes())
        different = [k for k in config if config[k] != reference.get(k)]
        if different:
            raise ValueError(f"JEPA and Benchmark training settings differ in {different}")
    config.update(arm=arm,mode=mode,concept_supervision=not blind,match_jepa_rng=True,
                  trainer_sha256=digest(Path(__file__)),control_sha256=digest(ROOT/"training/dozen_unlabeled.py"))
    manifest = folder/"config.json"
    if resume and manifest.is_file():
        if json.loads(manifest.read_bytes()) != config:
            raise ValueError("Resume settings, source or data differ")
    else:
        write(manifest,config)
    checkpoints = sorted(folder.glob("epoch-*.pt"))
    cp = TwinCheckpoint(folder,data,config,checkpoints[-1] if resume and checkpoints else None)
    args = SimpleNamespace(batch=BATCH,weight=4. if predictive else 0.,best=True,match_jepa_rng=True,
                           extra_full=True,extra_targets=None if blind else data,epoch_checkpoint=cp)
    started = time.monotonic()
    selected = visible(fit(model,data,valid,mode,args,epochs),blind)
    torch.set_float32_matmul_precision("highest")
    metrics = visible(evaluate(model,valid,predictive),blind)
    assert ("predicted_latent_mse" in metrics)==predictive
    terms = {} if blind else assess(model,valid,data.baseline(),slots(SIZE//2))
    assert len(terms)==(0 if blind else 12)
    if blind:
        assert data.fresh == data.reused == 0
        assert all(not row[1:].count_nonzero() for row in model.head.rows())
    net = folder/f"{arm}.nnue"
    save_bin(net,[*model.encoder.parameters(),*model.head.rows()])
    assert net.stat().st_size == 4*ref["evaluator_parameters"] == 604452
    meta = {k:ref[k] for k in ("width_per_side","general_joint_per_side","explicit_per_side",
            "unlabeled_per_side","evaluator_parameters","trainable_evaluator_parameters","definitions","notes")}
    if predictive:
        pred = net.with_suffix(".predictor")
        save_bin(pred,model.predictor.parameters())
        assert pred.stat().st_size == 4*temporal
        meta.update(training_only_predictor_parameters=temporal,predictor_sha256=digest(pred),
                    horizon=4,mask_fraction=.12,temporal_weight=4.,ema_update=.025)
    if blind:
        meta.update(general_joint_per_side=192,explicit_per_side=0,definitions={},
                    notes="All 384 activations are unlabeled. Only the position value is supervised. "
                          "The eight fixed-zero report rows are placeholders and cannot estimate concepts. "
                          "The initialization hash is measured before zeroing the nontrainable selectors.")
    meta.update(kind=arm+("384-million" if epochs==EPOCHS else "384-smoke"),
                mode=mode,concept_supervision=not blind,concept_outputs_valid=not blind,
                size=SIZE,batch=BATCH,epochs=epochs,seed=SEED,
                training_games=(data.description["end_exclusive"]-4)*500,
                training_positions=data.count,training_boards=data.nboards,validation_positions=len(valid[2]),
                validation_games=2000,streaming=data.description,device=DEVICE,initial_sha256=initial,
                metrics=metrics,selected_epoch=selected["selected_epoch"],selection="lowest validation sigmoid_mse",
                selected_metrics=selected,history=cp.history,named_terms=terms,control_sha256=ref["sha256"],
                sha256=digest(net),elapsed_s=round(time.monotonic()-started,2))
    write(net.with_suffix(".json"),meta)
    write(data.log,dict(status="complete",epochs=epochs,size=SIZE,
                        selected_epoch=selected["selected_epoch"],metrics=metrics))
    print("Complete",net,"best",selected["selected_epoch"],"validation",metrics,flush=True)
    return meta


def smoke(valid):
    with tempfile.TemporaryDirectory(prefix="benchmark384-smoke-") as tmp:
        data = SharedCorpus(ROOT,Path(tmp)/"labels",True)
        assert len(data.groups)==2
        rng = {}
        for arm in ARMS:
            folder = Path(tmp)/arm
            folder.mkdir()
            a = run(folder,data,valid,arm,2)
            if arm=="benchmark":
                assert data.fresh==2 and data.reused==2
            replay = folder/"replay"
            replay.mkdir()
            for path in ("epoch-01.pt","config.json"):
                (replay/path).write_bytes((folder/path).read_bytes())
            b = run(replay,data,valid,arm,2,True)
            assert a["sha256"]==b["sha256"] and a["history"]==b["history"]
            assert a.get("predictor_sha256")==b.get("predictor_sha256")
            assert bool(list(folder.rglob("*.predictor")))==(arm=="blind-jepa")
            for epoch in (1,2):
                state = torch.load(folder/f"epoch-{epoch:02}.pt",map_location="cpu",weights_only=True)
                assert any("predictor" in k for k in state["model"])==(arm=="blind-jepa")
                assert state["step"]==data.steps(BATCH)*epoch
                for key in ("rng","cuda_rng"):
                    if state[key] is not None:
                        saved = rng.setdefault((epoch,key),state[key])
                        assert torch.equal(saved,state[key]),(arm,epoch,key)
            assert a["selected_epoch"] == min(a["history"],key=lambda h:h["metrics"]["sigmoid_mse"])["epoch"]
            assert data.inputs==[trainer.fingerprint(x,y,i) for x,y,i,_ in data.groups]
            print("Smoke and epoch restart verified",arm,a["training_positions"],"starts",flush=True)
        print("All three arms matched epoch RNG states",flush=True)


def pending(arms,resume):
    result = []
    for arm in arms:
        folder = ARMS[arm]
        meta = folder/f"{arm}.json"
        if resume and meta.is_file():
            d = json.loads(meta.read_bytes())
            assert d["training_games"]==1000000 and d["sha256"]==digest(meta.with_suffix(".nnue"))
            if arm=="blind-jepa":
                assert d["predictor_sha256"]==digest(meta.with_suffix(".predictor"))
            print("Already complete",arm,flush=True)
            continue
        if not resume and ((folder/"config.json").exists() or meta.exists() or any(folder.glob("epoch-*.pt"))):
            raise FileExistsError(f"{folder} has an existing run. Use --resume to continue.")
        result.append(arm)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=ROOT)
    parser.add_argument("--size",type=int,choices=(SIZE,),default=SIZE)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--arm",choices=tuple(ARMS),default="benchmark")
    group.add_argument("--all",action="store_true")
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--resume",action="store_true")
    opts = parser.parse_args()
    os.chdir(ROOT)
    # Intercept progress writes in this process only, including Corpus and Checkpoint.
    trainer.write = write
    torch.set_num_threads(2)
    valid = dataset(0,4)
    assert len(valid[2])==106199
    if opts.smoke:
        return smoke(valid)
    arms = pending(ARMS if opts.all else [opts.arm],opts.resume)
    if not arms:
        return
    if not (opts.cache/"data/shard2003.npz").exists():
        raise FileNotFoundError("Expected --cache root with data/shard2003.npz")
    for arm in arms:
        folder = ARMS[arm]
        folder.mkdir(exist_ok=True)
        write(folder/"progress.json",dict(status="loading" if arm==arms[0] else "queued",size=SIZE,epochs=EPOCHS))
    data = SharedCorpus(opts.cache,opts.cache/"dozen-labels-v1",False)
    for arm in arms:
        print("Starting",arm,flush=True)
        run(ARMS[arm],data,valid,arm,EPOCHS,opts.resume)
        if DEVICE=="cuda":
            torch.cuda.empty_cache()


if __name__=="__main__":
    main()
