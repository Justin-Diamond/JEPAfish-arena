"""Matched 48k spatial JEPA pilot. Run from the project root.

Default trains named then blind. --arm trains either separately. --smoke uses
one shard, one epoch per arm and temporary exports. --preflight checks memory
without loading torch. There is no waiting or automatic background launch.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT/"models/grid384"
MAGIC = b"JPG38401"
WIDTH = 384
MIB = 1024**2
CAP = 1024*MIB


def preflight():
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("length",ctypes.c_uint32), ("load",ctypes.c_uint32)] + [
                (k,ctypes.c_uint64) for k in ("physical","free","commit","available","v","a","ext")]
        s = Status()
        s.length = ctypes.sizeof(s)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            raise ctypes.WinError()
        print("Available MiB", "physical",s.free//MIB,"commit",s.available//MIB,flush=True)
        if s.free < 3072*MIB or s.available < 6144*MIB:
            raise SystemExit("Insufficient host headroom. Need 3072 MiB free RAM and 6144 MiB free commit.")
    free = int(subprocess.check_output(["nvidia-smi","--id=0","--query-gpu=memory.free",
                                        "--format=csv,noheader,nounits"],text=True).strip())
    print("GPU free MiB",free,flush=True)
    if free < 1856:
        raise SystemExit("Insufficient GPU headroom. Need 1856 MiB free.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("named","blind","both"), default="both")
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--preflight",action="store_true")
    opts = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Training requires assertions")
    preflight()
    if opts.preflight:
        raise SystemExit(0)

import torch
from torch import nn
from wide import Model, Grid, NamedHead
from dozen_cnn import Aux, concepts
from dozen import DEVICE, EPOCHS, GAIN, SEED, OrderedData, auxiliary, dataset, digest, fit, evaluate, save_bin
from benchmark384 import REFERENCE, visible, write
from benchmark384_pilot import BATCH, prepare
from dozen_unlabeled import boards


class Spatial(Grid):
    """Reuse the mover-relative planes, CHW flatten and clip in wide.Grid.forward."""
    def __init__(self):
        nn.Module.__init__(self)
        self.spatial = nn.Sequential(
            nn.Conv2d(12,13,3,padding=1), nn.ReLU(),
            nn.Conv2d(13,32,3,padding=1,stride=2), nn.ReLU(),
            nn.Conv2d(32,23,1), nn.ReLU()
        ).to(memory_format=torch.channels_last)
        self.projection = nn.Linear(368, WIDTH)


class BlindHead(NamedHead):
    """Keep a scalar value readout. The eight report rows are inert placeholders."""
    def forward(self,z):
        return nn.functional.pad(nn.functional.linear(z,self.weight,self.bias), (0,8))

    def exported(self):
        return [nn.functional.pad(self.weight,(0,0,0,8)), nn.functional.pad(self.bias,(0,8))]


def make(blind):
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    torch.backends.cudnn.allow_tf32 = True
    m = Model()
    m.encoder = Spatial()
    m.head = (BlindHead if blind else NamedHead)(nn.Linear(WIDTH,9))
    m.predictor = nn.Sequential(nn.Linear(WIDTH,64), nn.ReLU(), nn.Linear(64,WIDTH))
    with torch.no_grad():
        m.predictor[-1].weight.mul_(.1)
        m.predictor[-1].bias.zero_()
        # Keep exactly the same trainable initialization for both arms.
        m.encoder.projection.bias[-24:].fill_(.5)
    z = torch.linspace(0,1,WIDTH).reshape(1,-1).requires_grad_()
    core = m.head(z)[:,1:]
    if blind:
        assert not core.count_nonzero() and not torch.autograd.grad(core.sum(),z)[0].count_nonzero()
    else:
        m.extra = Aux()
        torch.testing.assert_close(core,z[:,-8:])
        torch.testing.assert_close(m.extra(z),GAIN*z[:,-24:-8])
        g = torch.autograd.grad(core.sum()+m.extra(z).sum(),z)[0]
        assert g.nonzero()[:,1].tolist() == list(range(360,384))
    w,b = m.head.exported()
    torch.testing.assert_close(m.head(z),nn.functional.linear(z,w,b))
    assert sum(p.numel() for p in m.encoder.parameters()) == 147648
    assert sum(p.numel() for p in m.predictor.parameters()) == 49600
    assert sum(p.numel() for p in m.parameters()) == 148033+49600
    initial = hashlib.sha256(b"".join(p.detach().numpy().astype("<f4").tobytes()
                                      for p in m.parameters())).hexdigest()
    return m.to(DEVICE), initial


def export(model,path,blind):
    w,b = model.head.exported()
    assert w[1:].count_nonzero().item() == (0 if blind else 8) and not b[1:].count_nonzero()
    arrays = [*model.encoder.parameters(),w,b]
    assert [tuple(a.shape) for a in arrays] == [
        (13,12,3,3),(13,), (32,13,3,3),(32,), (23,32,1,1),(23,), (384,368),(384,), (9,384),(9,)]
    assert all(torch.isfinite(p).all() for p in arrays)
    raw = MAGIC+b"".join(p.detach().cpu().numpy().astype("<f4").tobytes() for p in arrays)
    assert len(raw) == 151113*4+8 == 604460
    predictor = path.with_suffix(".predictor")
    save_bin(predictor,model.predictor.parameters())
    assert predictor.stat().st_size == 49600*4
    path.write_bytes(raw)
    assert path.read_bytes() == raw


def rng_hash():
    return hashlib.sha256(torch.cuda.get_rng_state().numpy().tobytes()).hexdigest()


def run(folder,arm,train,valid,aux,baseline,ref,epochs):
    path = folder/(arm+".jpc")
    blind = arm == "blind"
    if blind:
        assert aux is None and not train.y[:,1:].count_nonzero() and not valid[1][:,1:].count_nonzero()
        print("Blind arm. The trainer's concept metrics are inert zero placeholders.",flush=True)
    else:
        assert aux.shape == (len(train.x),16)
    model,initial = make(blind)
    mask = rng_hash()
    control = json.loads(REFERENCE.with_name("unlabeled384.json").read_bytes())
    assert mask == control["initial_mask_rng_sha256"]
    args = SimpleNamespace(batch=BATCH,weight=4.,best=False,match_jepa_rng=True,
                           extra_full=True,extra_targets=aux)
    print("Training",arm,DEVICE,initial,flush=True)
    started = time.monotonic()
    fit(model,train,valid,"jepa",args,epochs)
    final_mask = rng_hash()
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32 = False
    metrics = visible(evaluate(model,valid,True),blind)
    terms = {} if blind else concepts(model,valid,baseline,WIDTH)
    if not blind:
        assert len(terms) == 12
        for k,term in zip(("material_mae","space_mae","activity_mae","safety_mae"),terms.values()):
            assert abs(term["mae"]-metrics[k]) < .001
    meta = dict(kind="grid384-"+arm,mode="blended",training_mode="jepa",
        seed=SEED,training_games=48000 if epochs==EPOCHS else 500,
        validation_games=2000 if epochs==EPOCHS else 500,
        training_positions=train.count,validation_positions=len(valid[2]),epochs=epochs,
        batch=BATCH,horizon=4,mask_fraction=.12,temporal_weight=4.,ema_update=.025,
        selection="final epoch",device=DEVICE,latent_width=WIDTH,size=WIDTH,
        encoder_parameters=147648,trainable_evaluator_parameters=148033,evaluator_parameters=151113,
        stored_evaluator_floats=151113,bytes=604460,training_only_predictor_parameters=49600,
        trainable_total=197633,explicit_per_side=0 if blind else 12,general_joint=384 if blind else 360,
        initial_sha256=initial,initial_mask_rng_sha256=mask,final_mask_rng_sha256=final_mask,
        concept_supervision=not blind,concept_outputs_valid=not blind,metrics=metrics,named_terms=terms,
        elapsed_s=round(time.monotonic()-started,2),max_reserved_mib=torch.cuda.max_memory_reserved()//MIB,
        architecture="Mover-relative 12x8x8 input. ReLU after 13-channel 3x3, 32-channel stride-two "
                     "3x3 and 23-channel 1x1 convolutions. Flatten CHW to 368, project to 384 and "
                     "clip to [0,1]. Scalar value. The four-ply residual predictor is training-only.",
        targets=("No concept losses or labels. Eight report rows are zero placeholders." if blind else
                 "Twelve mover/opponent pairs. First four at 376:384 and the rest at 360:376. "
                 "The target scales, offsets and loss weights match the named 384 pilot."),
        optimizer=control["optimizer"],reference_sha256=ref["sha256"],trainer_sha256=digest(Path(__file__)))
    if not blind:
        meta["definitions"] = ref["definitions"]
    twin = folder/("named.json" if blind else "blind.json")
    if twin.exists():
        other = json.loads(twin.read_bytes())
        for key in ("initial_sha256","initial_mask_rng_sha256","final_mask_rng_sha256","training_positions",
                    "validation_positions","epochs","batch","seed","trainable_evaluator_parameters"):
            assert meta[key] == other[key], key
    export(model,path,blind)
    meta.update(sha256=digest(path),predictor_sha256=digest(path.with_suffix(".predictor")))
    write(path.with_suffix(".json"),meta)
    print("Ready",path,metrics,"peak reserved MiB",meta["max_reserved_mib"],flush=True)


def train_arms(folder,arms,smoke):
    folder.mkdir(exist_ok=True,parents=True)
    for arm in arms:
        for ext in (".jpc",".predictor",".json"):
            path = folder/(arm+ext)
            if path.exists():
                raise FileExistsError(path)
    ref = json.loads(REFERENCE.with_suffix(".json").read_bytes())
    assert ref["sha256"] == digest(REFERENCE)
    assert (SEED,EPOCHS,BATCH) == (ref["seed"],ref["epochs"],ref["batch"])
    for arm in arms:
        print("Preparing",arm,flush=True)
        if smoke:
            valid = dataset(0,1)
            train = OrderedData(dataset(4,5))
            aux = baseline = None
            if arm == "named":
                aux = auxiliary(train.x)[0].mul_(GAIN)
                baseline = torch.tensor([v for t in ref["named_terms"].values() for v in t["training_mean"]],
                                        device=DEVICE,dtype=torch.float64)
            else:
                train.y[:,1:].zero_()
                valid[1][:,1:].zero_()
        elif arm == "named":
            valid = dataset(0,4)
            train,aux,baseline = prepare(ref)
        else:
            valid = boards(0,4,ref["validation_positions"])
            train = OrderedData(boards(4,100,ref["training_positions"]))
            baseline = aux = None
        if not smoke:
            assert (train.count,len(valid[2])) == (2583267,106199)
        # The CNN uses only the mover view. Keep both views in validation for rule checks.
        train.x = train.x[:,:1].contiguous()
        torch.cuda.empty_cache()
        run(folder,arm,train,valid,aux,baseline,ref,1 if smoke else EPOCHS)
        del train,valid,aux,baseline
        torch.cuda.empty_cache()


if __name__ == "__main__":
    os.chdir(ROOT)
    torch.set_num_threads(2)
    if DEVICE != "cuda":
        raise RuntimeError("CUDA required for this matched pilot")
    free,total = torch.cuda.mem_get_info()
    if free < CAP+640*MIB:
        raise RuntimeError("Insufficient GPU headroom after CUDA initialization")
    torch.cuda.set_per_process_memory_fraction(CAP/total)
    arms = ("named","blind") if opts.arm == "both" else (opts.arm,)
    if opts.smoke:
        with tempfile.TemporaryDirectory(prefix="grid384-") as tmp:
            train_arms(Path(tmp),arms,True)
    else:
        train_arms(DEST,arms,False)
