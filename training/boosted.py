"""Frozen Benchmark NNUE plus a calibrated, interpretable forecast correction."""
import hashlib
import json
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
import numpy as np
from train import Model, DEVICE, dataset, save_bin
from first_nnue import batches, eligible, NAMES, BATCH

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "models/baseline.nnue"
BASE = ROOT / "models/JEPA-Boosted.nnue"
SIDE = Path(str(BASE) + ".boost")
RUN = ROOT / "runs/boosted"
SEED = 751


def load_model():
    raw = torch.from_numpy(np.fromfile(SRC, dtype="<f4"))
    m = Model().requires_grad_(False).eval()
    offset = 0
    for p in [*m.encoder.parameters(), *m.head.parameters()]:
        p.copy_(raw[offset:offset+p.numel()].view_as(p))
        offset += p.numel()
    assert offset == len(raw)
    return m.to(DEVICE)


def fit_predictor(m, data, future):
    # The two models see exactly the same noisy contexts and batch order.
    torch.manual_seed(SEED)
    p = nn.Sequential(nn.Linear(512, 16), nn.ReLU(), nn.Linear(16, 512)).to(DEVICE)
    with torch.no_grad():
        p[2].weight.mul_(.05)
        p[2].bias.zero_()
    opt = torch.optim.AdamW(p.parameters(), lr=.001, fused=DEVICE=="cuda")
    x, y, ids = data
    for epoch, lr in enumerate((.001, .001, .0007, .0005, .00025, .0001)):
        opt.param_groups[0]["lr"] = lr
        for i in batches(ids, SEED + epoch):
            z = m.encoder(x[i])
            j = i + (6 if future else 0)
            goal = m.encoder(x[j]) if future else z
            context = z.masked_fill(torch.rand_like(z)<.12, 0)
            # Mask the predictor input only. The clean skip keeps the side totals
            # calibrated when the engine presents a complete board.
            pred = z + p(context)
            loss = F.mse_loss(pred, goal) + 3 * F.mse_loss(m.head(pred)[:, 1:], y[j, 1:])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        print("forecast" if future else "present", epoch+1, float(loss.detach()), flush=True)
    return p.requires_grad_(False).eval()


@torch.no_grad()
def measurements(m, data, p):
    x, y, ids = data
    parts = []
    for i in ids.split(BATCH):
        z = m.encoder(x[i])
        forecast = m.head(z + p(z))[:, 1:]
        base = m.head(z)[:, 0]
        parts.append(torch.cat([base[:, None], y[i], forecast, y[i+6, 1:]], 1))
    a = torch.cat(parts)
    base, target = a[:, 0], a[:, 1]
    now, pred, later = a[:, 2:].split(8, 1)
    # The new branch has exactly four signed inputs, no constant and no raw eval.
    difference = (pred-now).view(-1, 4, 2)
    gaps = difference[:, :, 0] - difference[:, :, 1]
    return gaps, target, base, now, pred, later


def fit_readout(x, target, base, *_):
    # Robust linear regression of current neural error on forecast minus rules.
    # Only the same training games enter the regression. No validation tuning.
    rhs = target - base
    w = torch.zeros(4, device=DEVICE)
    for _ in range(12):
        weight = 1.5 / (rhs - x @ w).abs().clamp_min(1.5)
        xt = (x * weight[:, None]).T
        w = torch.linalg.solve(xt @ x + 1.0 * torch.eye(4, device=DEVICE), xt @ rhs)
    return w


def metrics(w, x, target, base, now, pred, later):
    def average(t):
        return float(t.double().mean())
    def concept_err(t):
        a = t.abs().reshape(-1, 4, 2).double().mean((0, 2)).cpu()*torch.tensor([40,100,100,100])
        return dict(zip(NAMES, a.tolist()))
    def score(v):
        return dict(mae_pawns=average((v-target).abs()),
                    sigmoid_mse=average((torch.sigmoid(v/2)-torch.sigmoid(target/2)).square()))
    change = (x @ w).clamp(-1, 1)
    return dict(count=len(x), base_neural=score(base), corrected_neural=score(base+change),
                abs_correction_cp=100*average(change.abs()), clipped=average((change.abs()==1).float()),
                coefficients_pawns=dict(zip(NAMES, w.tolist())),
                future_mae=concept_err(pred-later), current_mae=concept_err(pred-now),
                copy_exact_current_mae=concept_err(now-later))


def pack(m, p, w, future):
    # Fold just the linear maps. This gives the exact score of the forecast
    # without constructing its entire 512-vector at every search node.
    weights = torch.stack([w, -w],1).flatten()
    row = weights @ m.head.weight[1:]
    folded = row @ p[2].weight
    bias = weights @ m.head.bias[1:] + row @ p[2].bias
    out = [p[0].weight, p[0].bias, folded, bias]
    if future:
        out.extend((p[2].weight, p[2].bias))
    return out, weights


def main():
    RUN.mkdir(exist_ok=True,parents=True)
    m = load_model()
    train, valid = dataset(4, 100), dataset(0, 4)
    train = (*train[:2], eligible(train[2], 6))
    valid = (*valid[:2], eligible(valid[2], 6))
    assert len(train[2])==2487267 and len(valid[2])==102199
    meta = dict(seed=SEED, training_games=48000, positions=len(train[2]),
                validation_games=2000, base="baseline.nnue", horizon=6, hidden=16,
                cap_cp=100, clean_skip=True, concept_weight=3, mask=.12, epochs=6, frozen_nnue=True, device=DEVICE)
    arrays, weights = [], []
    for mode in ("boosted", "present"):
        future = mode=="boosted"
        torch.set_float32_matmul_precision("high")
        p = fit_predictor(m, train, future)
        torch.set_float32_matmul_precision("highest")
        w = fit_readout(*measurements(m, train, p))
        meta[mode] = metrics(w, *measurements(m, valid, p))
        print(mode, meta[mode], flush=True)
        out, pair = pack(m, p, w, future)
        arrays.extend(out)
        weights.append(pair)
        save_bin(RUN/(mode+".predictor"), p.parameters())
    save_bin(BASE, [*m.encoder.parameters(), *m.head.parameters()])
    assert BASE.read_bytes() == SRC.read_bytes()
    save_bin(SIDE, arrays+weights)
    assert SIDE.stat().st_size == 100680
    meta["sha256"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE,SIDE)}
    BASE.with_suffix(".json").write_text(json.dumps(meta,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
