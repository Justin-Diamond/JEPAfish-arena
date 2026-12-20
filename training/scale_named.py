"""One 712-wide JEPA condition with four named channels in each shared view."""
import hashlib
import json
import time
from types import SimpleNamespace

import torch
from torch import nn
from torch.nn import functional as F

from scale import (DEST, DEVICE, EPOCHS, ROOT, SEED, OrderedData, Scaled,
                   dataset, digest, evaluate, fit, save_bin)


OUT = ROOT / "models/named/named712.nnue"
KEYS = ("material", "space", "activity", "king_safety")
SLOTS = [view * 356 + i for i in range(252, 256) for view in (0, 1)]


class Named(nn.Module):
    def __init__(self, source):
        super().__init__()
        self.weight = nn.Parameter(source.weight[:1].detach().clone())
        self.bias = nn.Parameter(source.bias[:1].detach().clone())
        selectors = torch.zeros(8, 712)
        selectors[torch.arange(8), SLOTS] = 1.
        self.register_buffer("selectors", selectors)
        self.register_buffer("offsets", torch.zeros(8))

    def rows(self):
        return torch.cat((self.weight, self.selectors)), torch.cat((self.bias, self.offsets))

    def forward(self, z):
        views = z.reshape(len(z), 2, 356)
        z = torch.cat((views[:, :, :256], views[:, :, 256:].detach()), 2).flatten(1)
        return F.linear(z, *self.rows())


def checksum(parameters):
    return hashlib.sha256(b"".join(p.detach().cpu().numpy().tobytes() for p in parameters)).hexdigest()


def check(head):
    z = torch.linspace(0, 1, 712).reshape(1, -1).requires_grad_()
    out = head(z)
    assert torch.equal(out[:, 1:], z[:, SLOTS])
    out[:, 1:].sum().backward(retain_graph=True)
    assert sorted(z.grad.nonzero()[:, 1].tolist()) == sorted(SLOTS)
    z.grad.zero_()
    out[:, 0].sum().backward()
    assert z.grad.view(2, 356)[:, 256:].count_nonzero() == 0
    assert head.weight.grad.view(2, 356)[:, 256:].count_nonzero() == 200
    head.zero_grad()


def main():
    OUT.parent.mkdir(exist_ok=True, parents=True)
    assert not any(f.exists() for f in (OUT, OUT.with_suffix(".predictor"), OUT.with_suffix(".json")))
    control = json.loads((DEST / "medium-free.json").read_bytes())
    train = OrderedData(dataset(4, 100))
    valid = dataset(0, 4)
    assert (train.count, len(valid[2])) == (2583267, 106199)
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision("high")
    m = Scaled(356, True)
    assert checksum(m.parameters()) == control["initial_sha256"]
    m.head = Named(m.head)
    with torch.no_grad():
        m.encoder.bias[252:256].fill_(.5)
    check(m.head)
    initial = checksum([*m.encoder.parameters(), *m.head.rows(), *m.predictor.parameters()])
    m.to(DEVICE)
    args = SimpleNamespace(batch=4096, weight=4., best=False, match_jepa_rng=True)
    start = time.time()
    print("Training", DEVICE, initial, flush=True)
    fit(m, train, valid, "jepa", args, EPOCHS)
    torch.set_float32_matmul_precision("highest")
    metrics = evaluate(m, valid, True)
    save_bin(OUT, [*m.encoder.parameters(), *m.head.rows()])
    predictor = OUT.with_suffix(".predictor")
    save_bin(predictor, m.predictor.parameters())
    assert OUT.stat().st_size == 280181 * 4 and predictor.stat().st_size == 91912 * 4
    terms = {}
    for j, key in enumerate(KEYS):
        indices = SLOTS[2*j:2*j+2]
        terms[key] = dict(indices=indices, cp_per_activation=(100*m.head.weight[0, indices].double()).tolist())
    report = dict(kind="named712", seed=SEED, batch=args.batch, epochs=EPOCHS,
                  training_games=48000, validation_games=2000, training_positions=train.count,
                  validation_positions=len(valid[2]), width_per_side=356, evaluator_parameters=280181,
                  trainable_evaluator_parameters=280181-8*713, unlabeled_per_side=100,
                  mask_fraction=.12, temporal_weight=args.weight, horizon=4,
                  training_only_predictor_parameters=91912, initial_sha256=initial,
                  sha256=digest(OUT), predictor_sha256=digest(predictor), metrics=metrics,
                  device=DEVICE, elapsed_s=round(time.time()-start, 2),
                  intervention="Fixed selectors expose indices 252–255 (zero-based) in each view. "
                               "These four shared biases start at 0.5. The linear value row is unconstrained.",
                  value_units="Raw mover-relative neural centipawns before clipping, rules and search. "
                              "Each list uses mover then opponent. Other channels can encode the same features.",
                  value_bias_cp=m.head.bias.item()*100, named_terms=terms,
                  control="medium-free", control_sha256=control["sha256"],
                  control_initial_sha256=control["initial_sha256"], control_metrics=control["metrics"],
                  metrics_minus_control={k: v-control["metrics"][k] for k, v in metrics.items()})
    OUT.with_suffix(".json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")
    print("Exported", OUT.name, metrics, terms, flush=True)


if __name__ == "__main__":
    main()
