"""Compare incremental and grid CNN evaluators with and without 12 concept labels.

Run .venv/Scripts/python.exe -B -u bench/grid384_quality.py to start or resume.
The 500-board run writes runs/single/grid384_quality.json. Each finished board
is first saved in a matching .partial.json checkpoint. A repeated invocation
checks an existing final result instead of replacing its recorded timings.
--check audits a complete panel without launching engines. --smoke exercises
both colors, full search budgets and checkpoint recovery in a temporary folder.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Lock
from time import monotonic, perf_counter_ns, sleep

import chess.engine
import numpy as np

from controls384_quality import (
    ROOT, OUT as SOURCE, BASE, FREE, ORIGINAL_48K, NETS, NORMAL, JOBS, STOCKFISH,
    OPTIONS, BUDGET, JUDGE_NODES, CAP, COUNT, SEED, BOOT, hash_file, rel, loss, evaluate,
)
from speed import read, send

OUT = SOURCE.with_name("grid384_quality.json")
EXE = ROOT / "engine/jepa-grid384.exe"
CNN, BLIND = "grid384", "grid384_blind"
FRESH = {BLIND: ROOT / "models/grid384/blind.jpc", CNN: ROOT / "models/grid384/named.jpc"}
CACHED = [FREE, BASE]


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    tmp = path.with_suffix(".json.tmp")
    tmp.write_bytes((json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n").encode())
    for attempt in range(40):
        try:
            tmp.replace(path)
            break
        except PermissionError:
            if attempt == 39:
                raise
            sleep(.15)


def setup():
    src = load(SOURCE)
    assert src["analysis_sha256"] == ORIGINAL_48K
    assert src["judge"] == "Stockfish 19" and src["judge_options"] == OPTIONS and src["cap"] == CAP
    assert src["budget"] == BUDGET == 16000 and src["judge_nodes"] == JUDGE_NODES == 60000
    assert src["threads_per_engine"] == 1 and src["player_hash_mb"] == 16 and src["jobs"] == JOBS == 2
    assert src["bootstrap"]["seed"] == SEED and src["bootstrap"]["draws"] == BOOT
    assert src["judge_searches"] == sum(1 + len(r["judge"]) for r in src["boards"])
    for k in ("source", "fen"):
        assert len(src["boards"]) == COUNT == 500 == len({r[k] for r in src["boards"]})
    files = {SOURCE, EXE, STOCKFISH, ROOT / "bench/controls384_quality.py"}
    files.update(ROOT / k for k in src["sha256"])
    models, engines = {}, {}
    for k in CACHED + list(FRESH):
        grid = k in FRESH
        net = FRESH[k] if grid else NETS[k]
        player = EXE if grid else NORMAL
        meta = net.with_suffix(".json")
        for path in (meta, net, player):
            if not path.is_file():
                raise SystemExit(f"Missing {path}. Run after both model exports and the engine build.")
        files.update([meta, net, player])
        m = models[k] = load(meta)
        labels = k in (BASE, CNN)
        assert m["training_games"] == 48000 and m["validation_games"] == 2000
        assert m["explicit_per_side"] == (12 if labels else 0) and m["sha256"] == hash_file(net)
        assert m["trainable_evaluator_parameters"] == 148033 and m["evaluator_parameters"] == 151113
        assert m["training_only_predictor_parameters"] == 49600
        assert net.stat().st_size == 151113 * 4 + (8 if grid else 0)
        if grid:
            assert m["latent_width"] == 384 and m["mode"] == "blended"
            assert m["training_mode"] == "jepa" and m["reference_sha256"] == models[BASE]["sha256"]
            assert m["concept_supervision"] is labels and m["concept_outputs_valid"] is labels
            assert net.read_bytes()[:8] == b"JPG38401"
            engines[k] = [rel(player), rel(net), "blended"]
        else:
            assert m["width_per_side"] == 192
            engines[k] = [rel(player), rel(net), "tuned"]
            assert engines[k] == src["engines"][k]
    for key in ("training_positions", "validation_positions", "epochs", "seed", "batch",
                "mask_fraction", "temporal_weight", "horizon"):
        assert len({m[key] for m in models.values()}) == 1, key
    assert models[FREE]["initial_sha256"] == models[BASE]["initial_sha256"]
    assert models[FREE]["initial_mask_rng_sha256"] == models[CNN]["initial_mask_rng_sha256"]
    for key in ("initial_sha256", "initial_mask_rng_sha256", "final_mask_rng_sha256"):
        assert models[CNN][key] == models[BLIND][key]
    assert models[BLIND]["sha256"] != models[CNN]["sha256"]
    hashes = {rel(p): hash_file(p) for p in sorted(files)}
    for path, digest in src["sha256"].items():
        assert hashes[path] == digest, path
    return src, dict(analysis_sha256=hash_file(Path(__file__)), sha256=hashes, engines=engines,
                     cached=CACHED, measured=list(FRESH), jobs=JOBS, budget=BUDGET,
                     threads_per_engine=1, player_hash_mb=16, judge="Stockfish 19",
                     judge_options=OPTIONS, judge_nodes=JUDGE_NODES, cap=CAP,
                     bootstrap=src["bootstrap"], method=src["method"])


def start(stack, net):
    p = stack.enter_context(subprocess.Popen([str(EXE)], cwd=EXE.parent, text=True,
                                             stdin=subprocess.PIPE, stdout=subprocess.PIPE))
    stack.callback(send, p, "quit")
    send(p, "uci")
    while read(p) != "uciok":
        pass
    for name, value in (("Threads", 1), ("Hash", 16), ("EvalFile", net), ("Mode", "blended")):
        send(p, f"setoption name {name} value {value}")
    return p


def search(p, board):
    send(p, "ucinewgame")
    send(p, "position fen " + board.fen())
    send(p, "isready")
    assert read(p) == "readyok"
    fields = meta = None
    begin = perf_counter_ns()
    send(p, f"go nodes {BUDGET}")
    while True:
        line = read(p)
        if line.startswith("info depth "):
            fields = line.split()
        if line.startswith("info string jepa "):
            meta = json.loads(line.removeprefix("info string jepa "))
        if line.startswith("bestmove "):
            elapsed = perf_counter_ns() - begin
            move = line.split()[1]
            break
    assert fields and meta and meta["mode"] == "blended" and meta["predictions"] == 0
    nodes, depth, ms = [int(fields[fields.index(k) + 1]) for k in ("nodes", "depth", "time")]
    assert board.parse_uci(move) in board.legal_moves and 0 < nodes <= BUDGET
    sign = 1 if board.turn else -1
    blend = [sign * meta[k] for k in ("neuralCp", "rulesCp", "evalCp")]
    assert meta["blendCp"] == blend
    return dict(move=move, nodes=nodes, depth=depth, uci_ms=ms, wall_ms=elapsed / 1e6,
                calls=0, horizon=None, bias_cp=None, blend_cp=blend)


def audit(row, old):
    players = row["players"]
    assert set(players) == set(CACHED) | set(FRESH)
    assert all(row[k] == old[k] for k in old.keys() - {"players", "judge"})
    assert all(players[k] == old["players"][k] for k in CACHED)
    assert all(row["judge"][m] == v for m, v in old["judge"].items())
    assert set(row["judge"]) == set(old["judge"]) | {a["move"] for a in players.values()}
    board = chess.Board(old["fen"])
    for m, v in row["judge"].items():
        assert v["move"] == m and abs(v["cp"]) <= CAP and v["nodes"] > 0
    for a in players.values():
        assert board.parse_uci(a["move"]) in board.legal_moves and 0 < a["nodes"] <= BUDGET
        assert a["calls"] == 0 and a["horizon"] is None and a["bias_cp"] is None
        cp, rules, total = a["blend_cp"]
        assert rules == old["players"][BASE]["blend_cp"][1] and total == int((cp + rules) / 2)
        assert all(a[f] == v for f, v in loss(row, a["move"]).items())


def collect(sample, config, checkpoint, replay_judge=False):
    done = {}
    if checkpoint.exists():
        partial = load(checkpoint)
        if partial["inputs"] != config:
            raise ValueError(f"Checkpoint inputs changed. Preserve {checkpoint} separately before restarting.")
        for index, row in partial["rows"].items():
            assert 0 <= int(index) < len(sample)
            audit(row, sample[int(index)])
            done[index] = row
    pending = [i for i in range(len(sample)) if str(i) not in done]
    print("Resuming at", len(done), "of", len(sample), "boards", flush=True)
    lock, stop = Lock(), Event()
    began = monotonic()

    def worker(indices):
        if not indices:
            return
        with ExitStack() as stack:
            engines = {k: start(stack, net) for k, net in FRESH.items()}
            sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH), cwd=str(STOCKFISH.parent), timeout=90))
            assert sf.id["name"] == "Stockfish 19"
            sf.configure(OPTIONS)
            for i in indices:
                if stop.is_set():
                    break
                old = sample[i]
                board = chess.Board(old["fen"])
                players = {k: old["players"][k] for k in CACHED}
                row = dict(old, players=players, judge=old["judge"].copy())
                for k in (reversed(FRESH) if i % 2 else FRESH):
                    players[k] = search(engines[k], board)
                if replay_judge and i == 0:
                    m = players[BASE]["move"]
                    assert evaluate(sf, board, JUDGE_NODES, board.parse_uci(m)) == old["judge"][m]
                for move in sorted({players[k]["move"] for k in FRESH} - row["judge"].keys()):
                    row["judge"][move] = evaluate(sf, board, JUDGE_NODES, board.parse_uci(move))
                for k in FRESH:
                    players[k].update(loss(row, players[k]["move"]))
                audit(row, old)
                with lock:
                    done[str(i)] = row
                    save(checkpoint, dict(inputs=config, rows=done))
                    n = len(done)
                    if n == 1 or n % 10 == 0 or n == len(sample):
                        print(n, "of", len(sample), "elapsed", round(monotonic() - began, 1), "s", flush=True)

    with ThreadPoolExecutor(JOBS) as pool:
        try:
            for future in as_completed([pool.submit(worker, pending[i::JOBS]) for i in range(JOBS)]):
                future.result()
        finally:
            stop.set()
    return [done[str(i)] for i in range(len(sample))]


def summarize(rows):
    n = len(rows)
    draws = np.random.default_rng(SEED).integers(n, size=(BOOT, n))

    def avg(x):
        return round(float(x.mean()), 5)

    def ci(x):
        return np.quantile(x[draws].mean(axis=1), [.025, .975]).round(5).tolist()

    means, stats, pairs = {}, {}, []
    for k in CACHED + list(FRESH):
        values = [r["players"][k] for r in rows]
        x = stats[k] = {f: np.asarray([a[f] for a in values]) for f in values[0]}
        m = means[k] = dict(match_pct=avg(x["match"] * 100))
        for field, key in (("acpl", "loss_cp"), ("forced_acpl", "forced_loss_cp"),
                           ("mean_depth", "depth"), ("mean_nodes", "nodes"), ("mean_uci_ms", "uci_ms"),
                           ("mean_wall_ms", "wall_ms"), ("mean_calls", "calls")):
            m[field], m[field + "_95"] = avg(x[key]), ci(x[key])
    for a, b in combinations(stats, 2):
        x, y = stats[a], stats[b]
        changed = x["move"] != y["move"]
        d = x["loss_cp"] - y["loss_cp"]
        forced = y["forced_cp"] - x["forced_cp"]
        depth = y["depth"] - x["depth"]
        assert not d[~changed].any() and not forced[~changed].any()
        pairs.append(dict(earlier=a, later=b, changed=int(changed.sum()),
                          acpl_saved=avg(d), acpl_saved_95=ci(d), depth_added=avg(depth), depth_added_95=ci(depth),
                          forced_cp_gain=avg(forced), forced_cp_gain_95=ci(forced),
                          forced_better_10cp=int((forced >= 10).sum()), forced_worse_10cp=int((forced <= -10).sum())))
    sparse, labeled, blind, named = (stats[k]["loss_cp"] for k in (FREE, BASE, BLIND, CNN))
    effects = dict(grid_with_labels=labeled-named, grid_without_labels=sparse-blind,
                   labels_incremental=sparse-labeled, labels_grid=blind-named,
                   grid_average=(sparse+labeled-blind-named)/2,
                   labels_average=(sparse+blind-labeled-named)/2,
                   extra_grid_gain_with_labels=(labeled-named)-(sparse-blind))
    return means, pairs, {k: dict(acpl_saved=avg(x), acpl_saved_95=ci(x)) for k, x in effects.items()}


def run(src, config, out, check=False, smoke=False):
    sample = src["boards"][:2] if smoke else src["boards"]
    checkpoint = out.with_suffix(".partial.json")
    if check:
        rows = load(out)["boards"]
    else:
        rows = collect(sample, config, checkpoint, replay_judge=smoke)
        if smoke:
            assert rows == collect(sample, config, checkpoint)
    for row, old in zip(rows, sample, strict=True):
        audit(row, old)
    means, pairs, effects = summarize(rows)
    if not smoke:
        assert all(means[k] == src["means"][k] for k in CACHED)
    assert hash_file(Path(__file__)) == config["analysis_sha256"]
    assert all(hash_file(ROOT/k) == h for k, h in config["sha256"].items())
    result = dict(config, positions=len(rows), training_games=48000, trainable_evaluator_parameters=148033,
                  reused_judge_searches=sum(1 + len(r["judge"]) for r in sample),
                  judge_searches=sum(1 + len(r["judge"]) for r in rows),
                  means=means, summary=pairs, effects_48k=effects, boards=rows,
                  notes="Four 384-activation evaluators trained with value supervision and masked four-ply JEPA. "
                        "dozen384 and grid384 also receive 12 concept targets per side. All searches use a "
                        "50/50 neural and piece-square blend with no live predictor. The incremental engines "
                        "reuse historical decisions and timings. Only missing forced moves are newly judged. "
                        "Positive effects indicate lower loss for the grid encoder or labeled training. "
                        "Paired intervals omit training seed variation and multiplicity correction. "
                        "Equal node budgets allow unequal wall time. This panel cannot establish Elo.")
    if check:
        assert result == load(out)
        print("Verified", out)
    else:
        save(out, result)
        assert load(out) == result
        checkpoint.unlink(missing_ok=True)
        print("New judge searches", result["judge_searches"] - result["reused_judge_searches"])
        if not smoke:
            print(means, effects)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--smoke", action="store_true")
    args = cli.parse_args()
    src, config = setup()
    if args.smoke:
        with TemporaryDirectory(prefix="grid384-quality-") as folder:
            out = Path(folder) / "smoke.json"
            run(src, config, out, smoke=True)
            run(src, config, out, check=True, smoke=True)
    else:
        run(src, config, OUT, check=args.check or OUT.exists())
