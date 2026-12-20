"""Measure the cost of root forecasts at the same completed alpha-beta depth."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np

from influence import positions, HASH, BOOK
from speed import ROOT, digest, search, start


def summarize(rows):
    indices = np.random.default_rng(42).integers(len(rows), size=(5000, len(rows)))
    summary = dict(positions=len(rows), moves_changed=sum(
        row["on"]["bestmove"] != row["off"]["bestmove"] for row in rows))
    for key in ("nodes", "wall_ns"):
        off, on = (np.array([row[arm][key] for row in rows]) for arm in ("off", "on"))
        sample = 100*(on[indices].sum(axis=1)/off[indices].sum(axis=1)-1)
        summary[key] = dict(off=int(off.sum()), on=int(on.sum()),
            median_off=float(np.median(off)), median_on=float(np.median(on)),
            fewer=int((on < off).sum()), more=int((on > off).sum()),
            change_pct=float(100*(on.sum()/off.sum()-1)),
            interval_pct=np.quantile(sample, [.025, .975]).tolist())
    return summary


def run(size):
    model = ROOT / "models" / ("large-fish.nnue" if size == "298k" else "JEPAfish-v1.nnue")
    exe = ROOT / "engine/jepa.exe"
    out = ROOT / f"bench/forecast_cost_{size}.json"
    starts = list(positions())
    result = dict(model=model.name, model_sha256=digest(model), engine_sha256=digest(exe),
        predictor_sha256=digest(Path(str(model)+".pred")), book_sha256=digest(BOOK),
        threads=1, hash_mib=HASH, timing="Shared host. UCI go to bestmove, excluding setup and hash reset.",
        intervals="Paired bootstrap of 300 boards, 5000 draws, seed 42. Percent change in pooled totals.",
        depths={})
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        plain = Path(tmp) / "control.nnue"
        shutil.copyfile(model, plain)
        players = {arm: (start(stack, exe, net, mode, HASH), mode)
                   for arm, net, mode in (("off", plain, "tuned"), ("on", model, "foresight"))}
        for proc, mode in players.values():
            search(proc, starts[0][1], None, mode, depth=6)
        for j, depth in enumerate((6, 8)):
            rows = []
            for i, (label, board) in enumerate(starts):
                row = dict(opening=label)
                for arm in (("off", "on") if (i+j)%2 else ("on", "off")):
                    proc, mode = players[arm]
                    r = search(proc, board, None, mode, depth=depth)
                    if r["depth"] != depth and not r["score"].startswith("mate "):
                        raise ValueError(f"Unfinished search at {label}")
                    row[arm] = r
                rows.append(row)
            stats = summarize(rows)
            print(depth, stats, flush=True)
            result["depths"][str(depth)] = dict(summary=stats, trials=rows)
    out.write_text(json.dumps(result, separators=(",", ":"))+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=("298k", "1m"), default="1m")
    run(parser.parse_args().size)
