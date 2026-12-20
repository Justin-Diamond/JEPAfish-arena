"""Offline paired activation ablations. Run from repository root, with no search."""
import json
import numpy as np
import torch

from scale import DEST, DEVICE, ROOT, Scaled, dataset, digest

TARGET = ROOT/"runs/scale/ablation.json"
KEYS = ("material", "space", "activity", "king_safety")
SHARDS = (4, 100)
FIT = 100_000
RIDGE = .5
BATCH = 4096


def fit_sample():
    # Reuse exactly the same valid-start indices for every model. Read in small
    # chunks so the sample never requires the full training set on the GPU.
    indices = np.linspace(0, 2583267-1, FIT, dtype=np.int64)
    boards, labels, n = [], [], 0
    for s in range(*SHARDS, 2):
        x, y, idx = dataset(s, s+2)
        a,b = np.searchsorted(indices, [n, n+len(idx)])
        i = idx[torch.from_numpy(indices[a:b]-n).to(DEVICE)]
        boards.append(x[i])
        labels.append(y[i,1:9])
        n += len(idx)
        del x, y, idx
    assert n == 2583267 and sum(map(len, boards)) == FIT
    return torch.cat(boards), torch.cat(labels)


def restore(name):
    path = DEST/f"{name}.nnue"
    meta = json.loads(path.with_suffix(".json").read_bytes())
    assert digest(path) == meta["sha256"] and meta["kind"] == name
    model = Scaled(meta["width_per_side"],name.endswith("-free"))
    raw = torch.from_numpy(np.fromfile(path, dtype="<f4"))
    offset = 0
    for param in [*model.encoder.parameters(), *model.head.parameters()]:
        param.copy_(raw[offset:offset+param.numel()].view_as(param))
        offset += param.numel()
    assert offset == len(raw) == meta["evaluator_parameters"]
    return model.eval().requires_grad_(False).to(DEVICE), meta


def probes(model, width, sample):
    """FP64 training moments. The final coordinates are selected separately in each view."""
    x, labels = sample
    d = width*2
    gram = torch.zeros((d+9,d+9),device=DEVICE,dtype=torch.float64)
    for board,y in zip(x.split(BATCH),labels.split(BATCH)):
        z = model.encoder(board)
        a = torch.cat((z,y,torch.ones_like(y[:,:1])),dim=1).double()
        gram += a.T@a
    gram = gram.cpu()
    mean = gram[-1,:-1]/len(x)
    gram = gram[:-1,:-1] - len(x)*mean[:,None]*mean[None,:]
    cols = torch.arange(d).reshape(2,width)
    groups = {"all":cols.flatten()}
    if width > 256:
        groups.update(original_slots=cols[:,:256].flatten(),added_slots=cols[:,256:].flatten())
    fits = {}
    for label,indices in groups.items():
        g = gram[indices][:,indices]
        g.diagonal().add_(RIDGE)
        weights = torch.linalg.solve(g,gram[indices,d:])
        bias = mean[d:]-mean[indices]@weights
        fits[label] = indices.to(DEVICE),weights.to(DEVICE),bias.to(DEVICE)
    return mean[:d].float().reshape(2,width).to(DEVICE), mean[d:].to(DEVICE), fits


def concept_scores(prediction, target):
    err = (prediction-target).abs().view(-1,4,2)
    mae = err.mean((0,2))*err.new_tensor([40,100,100,100])
    return dict(zip(KEYS,mae.tolist()))


def value_scores(output, y):
    pred, target = output[:,0], y[:,0]
    return dict(mae_pawns=(pred-target).abs().mean().item(),
                sigmoid_mse=(torch.sigmoid(pred/2)-torch.sigmoid(target/2)).square().mean().item(),
                concept_mae=concept_scores(output[:,1:], y[:,1:]))


def run(name, train, valid):
    model, meta = restore(name)
    width = meta["width_per_side"]
    mean, null, fits = probes(model, width, train)
    amounts = sorted({100,width-256}) if width>256 else []
    ablated = {n:[] for n in amounts}
    outputs, probes_by_group = [], {k:[] for k in fits}
    for boards in valid[0].split(BATCH):
        z = model.encoder(boards)
        outputs.append(model.head(z))
        for key,(ids,w,b) in fits.items():
            probes_by_group[key].append(z[:,ids].double()@w+b)
        for n in amounts:
            changed = z.view(-1,2,width).clone()
            changed[:,:,-n:] = mean[:,-n:]
            ablated[n].append(model.head(changed.flatten(1)))
    full = torch.cat(outputs).double()
    y = valid[1].double()
    base = value_scores(full,y)
    truth = meta["metrics"]
    errors = {k:abs(base[k]-truth[k]) for k in ("mae_pawns","sigmoid_mse")}
    for key,field in zip(KEYS,("material","space","activity","safety")):
        errors[field] = abs(base["concept_mae"][key]-truth[field+"_mae"])
    assert max(errors.values()) < 1e-4, (name,errors)
    result = dict(sha256=meta["sha256"],initial_sha256=meta["initial_sha256"],
                  metadata_abs_errors=errors,width_per_side=width,parameters=meta["evaluator_parameters"],
                  activation_means=mean[:,256:].tolist(),full=base,ablations={},probes={})
    for n,parts in ablated.items():
        modified = torch.cat(parts).double()
        row = value_scores(modified,y)
        shift = (modified[:,0]-full[:,0])*100
        row.update(total_removed=2*n, removed_per_side=n, start_index_in_each_view=width-n,
                   mae_change_pawns=row["mae_pawns"]-base["mae_pawns"],
                   sigmoid_mse_change=row["sigmoid_mse"]-base["sigmoid_mse"],
                   mean_abs_cp_change=shift.abs().mean().item(),
                   median_abs_cp_change=shift.abs().median().item(),
                   mean_signed_cp_change=shift.mean().item(),
                   fraction_shift_ge_10cp=(shift.abs()>=10).double().mean().item())
        result["ablations"][f"last{n}_per_side"]=row
    null_error = (null-y[:,1:]).square().view(-1,4,2).sum((0,2))
    for key,parts in probes_by_group.items():
        v = torch.cat(parts)
        r2 = 1-(v-y[:,1:]).square().view(-1,4,2).sum((0,2))/null_error
        result["probes"][key]=dict(mae=concept_scores(v,y[:,1:]),
                                    r2_vs_fit_mean=dict(zip(KEYS,r2.tolist())),macro_r2=r2.mean().item())
    return result


@torch.no_grad()
def main():
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    train = fit_sample()
    x,y,ids = dataset(0,4)
    assert len(ids)==106199
    valid = x[ids], y[ids]
    report = dict(device=DEVICE, validation_boards=len(ids),validation_games=2000,validation_shards=[0,3],
                  fit_positions=FIT,training_games=48000,training_shards=[4,99],
                  sampling="100,000 evenly spaced integer indices from 0 through 2,583,266 among train.dataset valid starts. Fit means are separate for each clipped channel and mover/opponent perspective. All validation starts are retained.",
                  intervention="At the frozen linear head only, replace the last N activations in each perspective with the corresponding fit means. Medium removes exactly 100 per side. Large also includes removal of all 200 per side. Small is the unmodified reference.",
                  units="Neural value in mover-relative pawns before any fixed rules or search. Shift and error changes are ablated minus intact. Sigmoid MSE compares sigmoid(value / 2) and sigmoid(target / 2). Material in pawns, other concept MAEs on a 0–100 scale.",
                  interpretation="Only free models block supervised gradients into added encoder columns. The head can still learn to use them. A matched ablation tests reliance, not whether training a smaller network would be worse. This is validation data used previously for model evaluation.",
                  probes="FP64 centered ridge with penalty 0.5 on slopes only. The first 256 slots and remaining slots are selected in both views. R² uses each target's training-sample mean as reference, pooled by concept across both sides. No retraining of the evaluator.",
                  models={})
    for group,names in [("medium",("free","baseline")),("large",("free","baseline","jepa")),
                        ("small",("jepa","baseline"))]:
        initials=set()
        for suffix in names:
            name=group+"-"+suffix
            row=run(name,train,valid)
            report["models"][name]=row
            initials.add(row["initial_sha256"])
            print(name,row["full"]["mae_pawns"],row["full"]["sigmoid_mse"],
                  [(key,val["mae_change_pawns"],val["sigmoid_mse_change"],val["mean_abs_cp_change"])
                   for key,val in row["ablations"].items()],flush=True)
        assert len(initials)==1, group
    if DEVICE=="cuda":
        report["peak_cuda_reserved_mib"]=torch.cuda.max_memory_reserved()/2**20
    TARGET.parent.mkdir(exist_ok=True,parents=True)
    TARGET.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
