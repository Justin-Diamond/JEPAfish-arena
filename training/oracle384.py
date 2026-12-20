"""Fit one horizon-conditioned residual predictor on frozen million-game JEPAfish.

Run --smoke for a temporary two-block test. For production use --cache <root>
where <root>/data contains shards 600 through 2003. Shards below 600 always
come from the project. The output manifest is written after export checks.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import time

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from scale import ROOT, DEVICE, SEED, Scaled, digest, save_bin
from train import relative_features
from single import forecast

SOURCE = ROOT/"models/dozen-million/dozen.nnue"
OUT = ROOT/"models/oracle384"
H = (2,4,6,8,10,12)
BATCH, BLOCK, EPOCHS = 8192, 16, 2
SHAPES = [(64,384),(64,),(384,64),(384,),(6,64)]


def write(path, obj):
    temp = path.with_suffix(".part")
    for attempt in range(100):
        try:
            temp.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf8")
            temp.replace(path)
            return
        except PermissionError:
            if attempt==99:
                raise
            time.sleep(.1)


@torch.no_grad()
def load(source=SOURCE,benchmark=False):
    ref = json.loads(source.with_suffix(".json").read_bytes())
    assert ref["training_games"] == 1000000 and ref["explicit_per_side"]==12
    m = Scaled(192,False)
    inputs = [(source,[*m.encoder.parameters(),*m.head.parameters()],"sha256")]
    if benchmark:
        assert ref["mode"]=="baseline" and ref["concept_supervision"] and "predictor_sha256" not in ref
    else:
        assert ref["horizon"] == 4
        inputs.append((source.with_suffix(".predictor"),m.predictor.parameters(),"predictor_sha256"))
    for path,params,key in inputs:
        assert digest(path)==ref[key]
        raw = torch.from_numpy(np.fromfile(path,dtype="<f4"))
        n = 0
        for p in params:
            p.copy_(raw[n:n+p.numel()].view_as(p))
            n += p.numel()
        assert n==len(raw) and torch.isfinite(raw).all()
    m.encoder.requires_grad_(False)
    m.head.requires_grad_(False)
    m.to(DEVICE)
    offsets = nn.Parameter(torch.zeros(len(H),64,device=DEVICE))
    params = [*m.predictor.parameters(),offsets]
    assert [tuple(p.shape) for p in params]==SHAPES
    assert sum(p.numel() for p in params)==49984
    assert {id(p) for p in m.parameters() if p.requires_grad}=={id(p) for p in params[:-1]}
    return m, offsets, ref


def matched(valid, turns):
    # Each index in 'valid' already guarantees four more annotated plies in
    # its game. Nine consecutive such indices guarantee twelve. Test before
    # concatenating shards and never include a short game's missing endpoint.
    assert 0<=valid[0] and valid[-1]+4<len(turns) and (np.diff(valid)>0).all()
    starts = valid[:-8][valid[8:]==valid[:-8]+8]
    assert len(starts) and starts[-1]+12<len(turns)
    assert all((turns[starts+h]==turns[starts]).all() for h in H)
    return starts


def block(shards, cache, fingerprints):
    xs,ys,indices = [],[],[]
    rows = starts4 = games = 0
    for number in shards:
        number = int(number)
        path = (ROOT if number<600 else cache)/f"data/shard{number:03d}.npz"
        with np.load(path) as d:
            x,y,valid = d["x"],d["y"],d["valid"]
        assert x.shape==(len(y),32) and y.shape[1]==10 and x.dtype==np.int16 and y.dtype==np.float32
        h = hashlib.sha256()
        for a in (x,y,valid):
            h.update(memoryview(a).cast("B"))
        value = h.hexdigest()
        assert fingerprints.setdefault(number,value)==value
        starts = matched(valid,y[:,9])
        games += 1+int((np.diff(starts)>1).sum())
        xs.append(x)
        ys.append(y)
        indices.append(starts+rows)
        rows += len(x)
        starts4 += len(valid)
    features = torch.from_numpy(np.concatenate(xs)).to(DEVICE)
    labels = torch.from_numpy(np.concatenate(ys)).to(DEVICE)
    ids = np.concatenate(indices)
    # Transform a few batches at a time to bound transient mirrored tensors.
    x = torch.empty((rows,2,32),device=DEVICE,dtype=torch.int16)
    y = torch.empty((rows,9),device=DEVICE)
    empty = torch.empty(0,device=DEVICE,dtype=torch.long)
    for lo in range(0,rows,65536):
        sl = slice(lo,lo+65536)
        x[sl],y[sl],_ = relative_features(features[sl],labels[sl],empty)
    return x,y,ids,starts4,games


def update(m, offsets, opt, x, y, i, index, benchmark=False):
    future = i+2*(index+1)
    with torch.no_grad():
        now = m.encoder(x[i])
        goal = None if benchmark else m.encoder(x[future])
        truth = y[future]
    opt.zero_grad(set_to_none=True)
    pred = forecast(m.predictor,now,offsets[index])
    # Frozen head still propagates the value and concept gradients to pred.
    out = m.head(pred)
    concept = F.smooth_l1_loss(out[:,1:],truth[:,1:],beta=.04)
    value = F.mse_loss(torch.sigmoid(out[:,0]/2),torch.sigmoid(truth[:,0]/2))
    raw = F.smooth_l1_loss(out[:,0],truth[:,0],beta=1.5)
    if benchmark:
        loss = value+.01*raw+.20*concept
        components = [loss,value,raw,concept]
    else:
        latent = F.mse_loss(pred,goal)
        loss = latent+value+.01*raw+.20*concept
        components = [loss,latent,value,raw,concept]
    loss.backward()
    nn.utils.clip_grad_norm_([*m.predictor.parameters(),offsets],5.)
    opt.step()
    return torch.stack(components).detach()


@torch.no_grad()
def validate(m, offsets, valid):
    x,y,ids,_,_ = valid
    groups = torch.as_tensor(ids,dtype=torch.long,device=DEVICE).split(BATCH)
    result = {}
    for index,h in enumerate(H):
        sums = torch.zeros(2,7,device=DEVICE,dtype=torch.float64)
        for i in groups:
            now = m.encoder(x[i])
            goal = m.encoder(x[i+h])
            target = y[i+h]
            pred = forecast(m.predictor,now,offsets[index])
            for row,v in enumerate((now,pred)):
                out = m.head(v)
                latent = (v-goal).square().mean(1)
                err = (out-target).abs()
                prob = (torch.sigmoid(out[:,0]/2)-torch.sigmoid(target[:,0]/2)).square()
                concepts = err[:,1:].reshape(len(i),4,2).mean(2)
                totals = torch.cat((latent[:,None],100*err[:,:1],prob[:,None],concepts),1)
                sums[row] += totals.double().sum(0)
        scores = {}
        for name,(a,b,c,d,e,f,g) in zip(("copy","forecast"),(sums/len(ids)).tolist()):
            scores[name] = dict(latent_mse=a,value_mae_cp=b,sigmoid_mse=c,material_mae_pawns=d*40,
                                space_mae=e*100,activity_mae=f*100,safety_mae=g*100)
        scores["gain_percent"] = {k:100*(1-scores["forecast"][k]/v) for k,v in scores["copy"].items()}
        result[str(h)] = scores
        print(h,"ply, MAE cp copy -> forecast",round(scores["copy"]["value_mae_cp"],3),
              round(scores["forecast"]["value_mae_cp"],3),flush=True)
    return result


@torch.no_grad()
def export(folder,m,offsets,valid,source=SOURCE):
    net = folder/"live.nnue"
    pred = folder/"live.nnue.pred"
    save_bin(net,[*m.encoder.parameters(),*m.head.parameters()])
    assert net.read_bytes()==source.read_bytes()
    assert offsets.abs().sum(1).min()>0
    save_bin(pred,[*m.predictor.parameters(),offsets])
    stream = np.fromfile(pred,dtype="<f4")
    assert len(stream)==49984 and np.isfinite(stream).all()
    n = 0
    tensors = []
    for shape in SHAPES:
        size = int(np.prod(shape))
        tensors.append(stream[n:n+size].reshape(shape))
        n += size
    w,b,v,c,bias = tensors
    z = m.encoder(valid[0][:32])
    x = z.cpu().numpy()
    for j in range(6):
        expected = np.clip(x+np.maximum(x@w.T+b+bias[j],0)@v.T+c,0,1)
        forecasted = forecast(m.predictor,z,offsets[j]).cpu().numpy()
        np.testing.assert_allclose(expected,forecasted,atol=1e-5,rtol=1e-5)
    return digest(net),digest(pred)


def run(folder,cache,smoke,source=SOURCE,benchmark=False):
    folder.mkdir(exist_ok=True,parents=True)
    for suffix in (".nnue",".nnue.pred",".json"):
        if (folder/("live"+suffix)).exists():
            raise FileExistsError(folder/("live"+suffix))
    started = time.monotonic()
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    stop,width = (8,2) if smoke else (2004,BLOCK)
    m,offsets,ref = load(source,benchmark)
    init = hashlib.sha256(b"".join(p.detach().cpu().numpy().astype("<f4").tobytes()
                                  for p in m.predictor.parameters())).hexdigest()
    if not benchmark:
        assert init==ref["predictor_sha256"]
    terms = ["total","value_sigmoid_mse","value_huber","concept_huber"]
    if not benchmark:
        terms.insert(1,"latent_mse")
    opt = torch.optim.AdamW([*m.predictor.parameters(),offsets],lr=.001,weight_decay=.01,fused=DEVICE=="cuda")
    fingerprints = {}
    groups = math.ceil((stop-4)/width)
    history = []
    progress = folder/"progress.json"
    for epoch in range(EPOCHS):
        rng = np.random.default_rng(SEED+epoch)
        order = rng.permutation(np.arange(4,stop))
        total = torch.zeros(len(terms),device=DEVICE,dtype=torch.float64)
        counts = np.zeros(len(H),dtype=np.int64)
        seen = nboards = starts4 = games = 0
        for j,lo in enumerate(range(0,len(order),width)):
            x,y,ids,short,g = block(order[lo:lo+width],cache,fingerprints)
            rng.shuffle(ids)
            index = rng.integers(len(H),size=len(ids),dtype=np.int64)
            counts += np.bincount(index,minlength=len(H))
            pos = torch.as_tensor(ids,dtype=torch.long,device=DEVICE)
            horizon = torch.from_numpy(index).to(DEVICE)
            for off in range(0,len(ids),BATCH):
                frac = (epoch*groups+j+off/len(ids))/(groups*EPOCHS)
                opt.param_groups[0]["lr"] = .0001+.00045*(1+math.cos(math.pi*frac))
                sl = slice(off,off+BATCH)
                total += len(pos[sl])*update(m,offsets,opt,x,y,pos[sl],horizon[sl],benchmark)
            seen += len(ids)
            nboards += len(x)
            starts4 += short
            games += g
            del x,y,ids,index,pos,horizon
            if not torch.isfinite(total).all():
                raise ValueError("Nonfinite predictor loss")
            state = dict(status="training",epoch=epoch+1,epochs=EPOCHS,block=j+1,blocks=groups,
                         positions=seen,loss=float(total[0]/seen),elapsed_s=round(time.monotonic()-started,2))
            write(progress,state)
            if j==0 or (j+1)%10==0 or j+1==groups:
                print(state,flush=True)
        assert counts.sum()==seen and counts.min()>0 and len(fingerprints)==stop-4
        if not smoke:
            assert (nboards,starts4)==(58759348,54759348)
        if history:
            assert history[0]["positions"]==seen and history[0]["eligible_games"]==games
        history.append(dict(epoch=epoch+1,positions=seen,eligible_games=games,
            samples_by_horizon=dict(zip(map(str,H),counts.tolist())),
            losses=dict(zip(terms,(total/seen).tolist(),strict=True))))
    torch.set_float32_matmul_precision("highest")
    validation_hashes = {}
    valid = block(range(4),cache,validation_hashes)
    assert valid[3]==106199 and validation_hashes.keys().isdisjoint(fingerprints)
    metrics = validate(m,offsets,valid)
    sha,pred_sha = export(folder,m,offsets,valid,source)
    kind = "oracle-benchmark384" if benchmark else "oracle384"
    result = dict(kind=kind+("-smoke" if smoke else ""),seed=SEED,epochs=EPOCHS,batch=BATCH,
        device=DEVICE,size=384,width_per_side=192,explicit_per_side=12,horizons=H,history=history,
        frozen_base=source.relative_to(ROOT).as_posix(),frozen_encoder_and_readouts=True,
        source_sha256=ref["sha256"],initial_predictor_sha256=init,
        latent_objective=not benchmark,warm_start=not benchmark,
        mode="baseline" if benchmark else "jepa",concept_supervision=True,concept_outputs_valid=True,
        sha256=sha,predictor_sha256=pred_sha,trainer_sha256=digest(Path(__file__)),
        evaluator_parameters=151113,trainable_evaluator_parameters=148033,predictor_parameters=49984,
        tuned_parameters_this_run=49984,stored_parameters=151113+49984,bytes=4*(151113+49984),
        training_games=(stop-4)*500,eligible_training_games=games,training_positions=seen,
        training_boards=nboards,training_samples=EPOCHS*seen,validation_games=2000,
        eligible_validation_games=valid[4],validation_positions=len(valid[2]),validation=metrics,
        streaming=dict(first_shard=4,end_exclusive=stop,shards_per_block=width,
            shard_sha256=hashlib.sha256(json.dumps(fingerprints,sort_keys=True).encode()).hexdigest(),
            validation_sha256=validation_hashes),
        initialization=("Fresh seeded predictor" if benchmark else "Original 4-ply weights")+
                       " plus six all-zero 64-dimensional biases.",
        layout="Little-endian float32 [64,384], [64], [384,64], [384], [6,64]. Add the horizon "
               "row to the first affine output before ReLU. Clip residual plus current latent to [0,1].",
        sampling="One uniform horizon draw per 12-ply-safe start each pass. Shuffle shards then "
                 "positions within each block. Identical validation positions for all horizons.",
        targets="Future recorded game positions, same mover perspective. Annotation targets are "
                "clipped to +/-14 pawns. Copy uses the current latent and frozen head on the same rows. "
                "These errors measure annotated continuations and do not estimate minimax error or Elo.",
        loss=("" if benchmark else "Latent MSE + ") +
             "sigmoid(value/2) MSE + 0.01 times value Huber (beta 1.5) + 0.20 times "
             "core four concept Huber (beta 0.04). Frozen head. Unmasked current input.",
        optimizer="AdamW, weight decay 0.01, gradient norm cap 5, cosine LR 0.001 to 0.0001.",
        elapsed_s=round(time.monotonic()-started,2),
        peak_reserved_mib=torch.cuda.max_memory_reserved()//2**20 if DEVICE=="cuda" else None)
    if benchmark:
        result["entrypoint_sha256"] = digest(Path(__file__).with_name("oracle_benchmark.py"))
        result["control"] = ("Future annotations and the four core concept pairs supervise the new predictor. "
                             "Latent MSE is a validation diagnostic only. The base evaluator, predictor "
                             "initialization and loss differ from Oracle JEPAfish.")
    write(folder/"live.json",result)
    write(progress,dict(status="complete",epochs=EPOCHS,elapsed_s=result["elapsed_s"],positions=seen))
    print("Verified",folder,"seconds",result["elapsed_s"],flush=True)


def main(source=SOURCE,folder=OUT,benchmark=False,description=__doc__):
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--cache",type=Path,default=ROOT)
    parser.add_argument("--smoke",action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(2)
    if DEVICE=="cuda":
        free,total = torch.cuda.mem_get_info()
        if free<1536*2**20:
            raise RuntimeError("Insufficient CUDA headroom")
        torch.cuda.set_per_process_memory_fraction(min(1.,1024**3/total))
    if args.smoke:
        with tempfile.TemporaryDirectory(prefix="oracle384-") as tmp:
            run(Path(tmp),args.cache,True,source,benchmark)
    else:
        if not (args.cache/"data/shard2003.npz").is_file():
            raise FileNotFoundError("Pass --cache with a data/shard2003.npz underneath")
        run(folder,args.cache,False,source,benchmark)


if __name__=="__main__":
    main()
