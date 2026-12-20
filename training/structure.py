"""Alternative neural concept readouts on the same frozen JEPA features."""

import torch


def neighbors(board):
    """Counts on adjacent files, rank by rank, without wraparound."""
    adj = torch.zeros_like(board)
    adj[..., :-1] += board[..., 1:]
    adj[..., 1:] += board[..., :-1]
    return adj


def targets(x):
    """Both sides' pawn soundness in side-to-move order. Each view pushes upward."""
    p = torch.zeros((*x.shape[:2], 65), device=x.device)
    p.scatter_(-1, x.long().clamp_max(64), 1.0)
    pawns = p[..., :64].view(-1, 2, 8, 8)
    extra = (pawns.sum(-2) - 1).clamp_min(0).sum(-1)
    adj = neighbors(pawns)
    friends = adj.sum(-2, keepdim=True) > 0
    isolated = (pawns * ~friends).sum((-2, -1))
    # Enemy pawns two ranks ahead on adjacent files attack the next push.
    # The proxy ignores non-pawn pieces and temporary blockers.
    exposed = torch.zeros_like(pawns)
    exposed[:, :, :-2] = adj.flip((1, 2))[:, :, 2:]
    unsupported = adj.cumsum(-2) == 0
    backward = (pawns * (friends & unsupported & (exposed > 0))).sum((-2, -1))
    return (1 - (extra + 0.75 * isolated + 0.5 * backward) / 8).clamp(0, 1)


@torch.no_grad()
def replace_readouts(model, train, valid, batch):
    """Preserve material and king safety. Learn a two-sided pawn structure probe."""
    x, _, ids = train
    gram = torch.zeros((513, 513), device=x.device, dtype=torch.float64)
    rhs = gram.new_zeros((513, 2))
    for i in ids.split(batch):
        z = model.encoder(x[i])
        a = torch.cat((z, torch.ones_like(z[:, :1])), 1)
        gram += a.T @ a
        rhs += a.T @ targets(x[i])
    # Small ridge for nearly inactive latent features, with unpenalized intercept.
    gram.diagonal()[:-1] += 1.0
    readouts = torch.linalg.solve(gram, rhs).float()
    for layer, fit in (
        (model.head.weight, readouts[:-1].T),
        (model.head.bias, readouts[-1]),
    ):
        layer[3:5].copy_((layer[3:5] + layer[5:7]) * 0.5)
        layer[5:7].copy_(layer[7:9])
        layer[7:9].copy_(fit)

    x, y, ids = valid
    rows = []
    for i in ids.split(batch):
        z = model.encoder(x[i])
        current = model.head(z)
        future = model.head(model.forecast(z))
        actual = targets(x[i])
        later = targets(x[i + 4])
        activity = (y[i, 3:5] + y[i, 5:7]) * 0.5
        rows.append(
            torch.stack(
                (
                    actual,
                    current[:, 7:9],
                    later,
                    future[:, 7:9],
                    activity,
                    current[:, 3:5],
                ),
                -1,
            ).reshape(-1, 6)
        )
    data = torch.cat(rows).double()
    truth, estimate, later, forecast, activity, predicted = data.T
    return {
        "activity_mae_points": (predicted - activity).abs().mean().item() * 100,
        "structure_mae_points": (truth - estimate).abs().mean().item() * 100,
        "structure_correlation": torch.corrcoef(data[:, :2].T)[0, 1].item(),
        "structure_copy_4ply_mae_points": (later - estimate).abs().mean().item() * 100,
        "structure_forecast_4ply_mae_points": (later - forecast).abs().mean().item()
        * 100,
    }
