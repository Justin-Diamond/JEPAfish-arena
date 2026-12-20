"""Train a fresh twelve-concept evaluator on a million games in twenty shuffled blocks.

Run from the repository root with --cache <folder containing data/shard600.npz>.
--smoke exercises two tiny blocks, restart and cache reuse in an isolated temp dir.
--resume continues from the last complete epoch of the same size and corpus.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

import numpy as np
import torch

from million import Blocks,ROOT
from dozen import (DEVICE, SEED, GAIN, OUT, auxiliary, assess, decode, digest,
                   evaluate, fit, save_bin, dataset, labels)
from dozen_width import make, slots
from extra_labels import _paths

BATCH=8192
DEST=ROOT/"models/dozen-million"
DENOM=(6,6,27,27,8,8,8,8,8,8,16,16,1,1,4,4)


def write(path,value):
    tmp=path.with_suffix(".part")
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(path)


def fingerprint(*arrays):
    h=hashlib.sha256()
    for a in arrays:
        h.update(memoryview(a).cast("B"))
    return h.hexdigest()


@torch.no_grad()
def pack(x):
    """Store exact counts before applying offsets. Compute only the two chosen N/Q features."""
    out=torch.empty(len(x),16,device=x.device,dtype=torch.uint8)
    div=x.new_tensor(DENOM[4:])
    for b,part in zip(x.split(65536),out.split(65536)):
        part[:,4:]=(labels(b)*div).round().byte()
        ids=b[:,0].long()
        sq=ids%64
        f,r=sq%8,sq//8
        center=torch.minimum(torch.minimum(f,7-f),torch.minimum(r,7-r))
        own=ids<384
        occ=((1<<sq)*(ids<768)).sum(1)
        white=((1<<sq)*own).sum(1)
        bits=1<<torch.arange(64,device=x.device)
        for j in (0,1):
            piece=ids-384*j
            part[:,j]=(center*((piece>=64)&(piece<128))).sum(1).clamp_max(6)
            rows,col=torch.where((piece>=256)&(piece<320))
            friendly=white if j==0 else (occ^white)
            attacks=(_paths(x.device)[ids[rows,col]]&occ[rows,None])==0
            moves=attacks&((bits&friendly[rows,None])==0)
            totals=ids.new_zeros(len(ids))
            totals.scatter_add_(0,rows,moves.sum(1))
            part[:,2+j]=totals.clamp_max(27)
    return out


def unpack(raw):
    aux=raw.float()/raw.new_tensor(DENOM)
    for j in (4,10):
        aux[:,j:j+2]=(.25+.12*raw[:,j:j+2].float()).clamp_max(1.)
    return aux


class Corpus(Blocks):
    def __init__(self,cache,folder,smoke):
        super().__init__(cache,stop=8 if smoke else 2004,width=2 if smoke else 100)
        if not smoke:
            assert self.nstarts==54759348 and self.nboards==58759348
        self.folder=folder
        self.folder.mkdir(parents=True,exist_ok=True)
        self.inputs=[fingerprint(x,y,i) for x,y,i,_ in self.groups]
        self.totals={}
        self.fresh=0
        self.reused=0
        self.active=None

    def __getitem__(self,ids):
        return self.active[ids]

    @torch.no_grad()
    def prepare(self,n,x,y):
        x0,y0,ids,_=self.groups[n]
        assert len(x)==len(x0)
        path=self.folder/(self.inputs[n]+".npy")
        info=path.with_suffix(".json")
        if path.is_file() and info.is_file():
            desc=json.loads(info.read_bytes())
            array=np.load(path,allow_pickle=False)
            assert array.shape==(len(x),16) and array.dtype==np.uint8 and fingerprint(array)==desc["hash"]
            raw=torch.from_numpy(array).to(DEVICE)
            self.totals[n]=desc["sums"]
            self.reused+=1
        else:
            raw=pack(x)
            aux=unpack(raw)
            selected=torch.from_numpy(ids).to(DEVICE,dtype=torch.long)
            values=torch.cat((y[selected,1:].sum(0,dtype=torch.float64),
                              aux[selected].sum(0,dtype=torch.float64)))
            counts=raw[:,[4,5,10,11]][selected].sum(0,dtype=torch.float64)
            self.totals[n]=decode(values[None],counts[None])[0].tolist()
            array=raw.cpu().numpy()
            tmp=path.with_suffix(".tmp")
            with tmp.open("wb") as f:
                np.save(f,array,allow_pickle=False)
            tmp.replace(path)
            write(info,dict(hash=fingerprint(array),sums=self.totals[n]))
            self.fresh+=1
        result=unpack(raw)
        if n not in self.verified:
            ix=torch.linspace(0,len(x)-1,steps=min(1024,len(x)),device=DEVICE).long()
            target,counts=auxiliary(x[ix])
            torch.testing.assert_close(result[ix],target,rtol=0,atol=1e-7)
            torch.testing.assert_close(raw[ix][:,[4,5,10,11]].float(),counts,rtol=0,atol=0)
            self.verified.add(n)
        return result.mul_(GAIN)

    def batches(self,epoch,size):
        # Consume the parent's deterministic block and batch ordering unchanged.
        source=super().batches(epoch,size)
        order=np.random.default_rng(SEED+epoch).permutation(len(self.groups))
        for j,index in enumerate(order,1):
            n=int(index)
            began=time.monotonic()
            seen=0
            expected=len(self.groups[n][2])
            while seen<expected:
                x,y,ids=next(source)
                if not seen:
                    self.active=self.prepare(n,x,y)
                    ready=time.monotonic()
                    print(f"Epoch {epoch+1} block {j}/{len(order)} targets ready in {ready-began:.2f}s",flush=True)
                seen+=len(ids)
                yield x,y,ids
                del x,y,ids
            assert seen==expected
            self.active=None
            if DEVICE=="cuda":
                torch.cuda.synchronize()
            self.progress.update(epoch=epoch+1,block=j,blocks=len(order),cache_new=self.fresh,
                                 cache_reused=self.reused,block_seconds=round(time.monotonic()-began,2),
                                 training_seconds=round(time.monotonic()-ready,2))
            write(self.log,self.progress)
            print("Block complete",self.progress,flush=True)
        assert next(source,None) is None

    def baseline(self):
        assert len(self.totals)==len(self.groups)
        return torch.tensor([self.totals[i] for i in range(len(self.groups))],
                            device=DEVICE,dtype=torch.float64).sum(0)/self.count


class Checkpoint:
    def __init__(self,folder,data,config,latest=None):
        self.folder=folder
        self.data=data
        self.config=config
        self.latest=latest
        self.history=[]
        data.progress=dict(status="training",size=config["size"],epochs=config["epochs"])
        data.log=folder/"progress.json"
        data.verified=set()

    def restore(self,m,target,opt):
        if self.latest is None:
            return
        state=torch.load(self.latest,map_location="cpu",weights_only=True)
        assert state["config"]==self.config
        m.load_state_dict(state["model"])
        target.load_state_dict(state["target"])
        opt.load_state_dict(state["optimizer"])
        self.history=state["history"]
        self.data.totals=state["totals"]
        torch.set_rng_state(state["rng"])
        if DEVICE=="cuda":
            torch.cuda.set_rng_state(state["cuda_rng"])
        print("Restarting after epoch",state["epoch"],"step",state["step"],flush=True)
        return state["epoch"],state["step"],state["best_model"],state["best_stats"]

    def save(self,epoch,step,m,target,opt,metrics,best_model,best_stats):
        assert best_model is not None and len(self.history)==epoch-1
        self.history.append(dict(epoch=epoch,step=step,metrics=metrics))
        state=dict(config=self.config,epoch=epoch,step=step,model=m.state_dict(),target=target.state_dict(),
                   optimizer=opt.state_dict(),best_model=best_model,best_stats=best_stats,history=self.history,
                   totals=self.data.totals,rng=torch.get_rng_state(),
                   cuda_rng=torch.cuda.get_rng_state() if DEVICE=="cuda" else None)
        path=self.folder/f"epoch-{epoch:02}.pt"
        if path.exists():
            raise FileExistsError(path)
        tmp=path.with_suffix(".tmp")
        torch.save(state,tmp)
        tmp.replace(path)
        self.data.progress.update(completed=epoch,best=best_stats)
        write(self.data.log,self.data.progress)
        print("Checkpoint",path.name,"best epoch",best_stats["selected_epoch"],flush=True)


def run(folder,data,valid,size,epochs,resume=False):
    width=size//2
    control=OUT if size==520 else OUT.with_name("dozen384.nnue")
    ref=json.loads(control.with_suffix(".json").read_bytes())
    assert ref["sha256"]==digest(control)
    model,initial=make(width)
    assert initial==ref["initial_sha256"]
    model.to(DEVICE)
    config=dict(size=size,epochs=epochs,batch=BATCH,seed=SEED,train_hashes=data.inputs,device=DEVICE,
                validation_hashes=[digest(ROOT/f"data/shard{i:03}.npz") for i in range(4)],
                initial_sha256=initial,source_hashes={n:digest(ROOT/"training"/(n+".py")) for n in
                ("dozen_million","dozen","dozen_width","train","scale","million","extra_labels","named10")})
    manifest=folder/"config.json"
    if resume and manifest.exists():
        if json.loads(manifest.read_bytes())!=config:
            raise ValueError("Resume settings, code or source data differ")
    else:
        write(manifest,config)
    checkpoints=sorted(folder.glob("epoch-*.pt"))
    cp=Checkpoint(folder,data,config,checkpoints[-1] if resume and checkpoints else None)
    args=SimpleNamespace(batch=BATCH,weight=4.,best=True,match_jepa_rng=True,
                         extra_full=True,extra_targets=data,epoch_checkpoint=cp)
    started=time.monotonic()
    selected=fit(model,data,valid,"jepa",args,epochs)
    torch.set_float32_matmul_precision("highest")
    metrics=evaluate(model,valid,True)
    terms=assess(model,valid,data.baseline(),slots(width))
    net=folder/"dozen.nnue"
    predictor=folder/"dozen.predictor"
    save_bin(net,[*model.encoder.parameters(),*model.head.rows()])
    save_bin(predictor,model.predictor.parameters())
    assert net.stat().st_size==4*ref["evaluator_parameters"]
    assert predictor.stat().st_size==4*ref["training_only_predictor_parameters"]
    meta=dict(ref,kind="dozen-million" if data.count==54759348 else "dozen-smoke",size=size,
              batch=BATCH,epochs=epochs,training_games=(data.description["end_exclusive"]-4)*500,
              training_positions=data.count,training_boards=data.nboards,validation_positions=len(valid[2]),
              validation_games=2000,streaming=data.description,device=DEVICE,initial_sha256=initial,
              metrics=metrics,selected_epoch=selected["selected_epoch"],selection="lowest validation sigmoid_mse",
              selected_metrics=selected,history=cp.history,named_terms=terms,control_sha256=ref["sha256"],
              sha256=digest(net),predictor_sha256=digest(predictor),elapsed_s=round(time.monotonic()-started,2))
    write(net.with_suffix(".json"),meta)
    write(data.log,dict(status="complete",epochs=epochs,size=size,selected_epoch=selected["selected_epoch"],metrics=metrics))
    print("Complete",net,"best",selected["selected_epoch"],"validation",metrics,flush=True)
    return meta


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=ROOT)
    parser.add_argument("--size",type=int,choices=(384,520),default=520)
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--resume",action="store_true")
    opts=parser.parse_args()
    os.chdir(ROOT)
    torch.set_num_threads(2)
    began=time.monotonic()
    valid=dataset(0,4)
    assert len(valid[2])==106199
    if opts.smoke:
        with tempfile.TemporaryDirectory(prefix="dozen-smoke-") as tmp:
            folder=Path(tmp)
            data=Corpus(ROOT,folder/"labels",True)
            a=run(folder,data,valid,opts.size,2)
            assert len(data.groups)==2 and data.fresh==2 and data.reused==2
            replay=folder/"replay"
            replay.mkdir()
            (replay/"epoch-01.pt").write_bytes((folder/"epoch-01.pt").read_bytes())
            (replay/"config.json").write_bytes((folder/"config.json").read_bytes())
            b=run(replay,data,valid,opts.size,2,True)
            assert a["sha256"]==b["sha256"] and a["predictor_sha256"]==b["predictor_sha256"]
            assert a["history"]==b["history"]
            print("Smoke and epoch restart verified",a["training_positions"],"starts",round(time.monotonic()-began,2),"s")
        return
    if DEST.exists() and not opts.resume:
        raise FileExistsError("Output folder already exists. Use --resume for an incomplete run.")
    if opts.resume and (not DEST.exists() or (DEST/"dozen.json").exists()):
        raise ValueError("No incomplete run to resume")
    if not (opts.cache/"data/shard2003.npz").exists():
        raise FileNotFoundError("Expected --cache root with data/shard2003.npz")
    DEST.mkdir(exist_ok=opts.resume)
    write(DEST/"progress.json",dict(status="loading",size=opts.size,epochs=10))
    data=Corpus(opts.cache,opts.cache/"dozen-labels-v1",False)
    run(DEST,data,valid,opts.size,10,opts.resume)


if __name__=="__main__":
    main()
