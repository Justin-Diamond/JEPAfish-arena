"""Pair million-game JEPAfish Large with the cached 384 on 500 identical positions.

Run after Large finishes. --check audits a saved result without running engines.
--smoke uses a temporary zero-padded 384 and four positions only.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from controls384_quality import (ROOT, MILLION as SOURCE, BIG, NETS, NORMAL, JOBS,
    COUNT, CAP, BOOT, SEED, BUDGET, STOCKFISH, OPTIONS, JUDGE_NODES, hash_file,
    rel, worker, audit)

EXE = ROOT/"engine/jepa-1040.exe"
NET = ROOT/"models/large384-million/large.nnue"
LARGE = "large1040"
OUT = SOURCE.with_name("large_quality.json")


def setup(smoke):
    src = json.loads(SOURCE.read_bytes())
    generator = ROOT/"bench/controls384_quality.py"
    assert src["analysis_sha256"] == hash_file(generator)
    assert src["judge_options"] == OPTIONS and src["judge"] == "Stockfish 19"
    assert src["judge_nodes"] == JUDGE_NODES == 60000 and src["budget"] == BUDGET == 16000
    assert src["cap"] == CAP and src["jobs"] == JOBS == 2
    assert src["threads_per_engine"] == 1 and src["player_hash_mb"] == 16
    assert src["bootstrap"]["seed"] == SEED and src["bootstrap"]["draws"] == BOOT
    assert src["engines"][BIG] == [rel(NORMAL), rel(NETS[BIG]), "tuned"]
    assert src["judge_searches"] == sum(1 + len(r["judge"]) for r in src["boards"])
    for key in ("fen", "source"):
        assert len(src["boards"]) == COUNT == 500 == len({r[key] for r in src["boards"]})
    ref = NETS[BIG].with_suffix(".json")
    files = {SOURCE, generator, STOCKFISH, NORMAL, NETS[BIG], ref, EXE, ROOT/"engine/large384.py",
             ROOT/"bench/presearch_quality.py", ROOT/"bench/single_quality.py",
             ROOT/"bench/speed.py", ROOT/"bench/acpl.py", ROOT/"bench/dozen_quality.py",
             ROOT/"bench/single_extended.py"}
    if not smoke:
        manifest = NET.with_suffix(".json")
        if not manifest.is_file():
            raise SystemExit(f"Waiting for completed training export {manifest}")
        m, b = (json.loads(p.read_bytes()) for p in (manifest, ref))
        assert m["kind"] == "large384-million" and m["mode"] == "jepa"
        assert m["concept_supervision"] and m["concept_outputs_valid"]
        assert m["training_games"] == 1000000 and m["explicit_per_side"] == 12
        assert m["width_per_side"] == 520 and m["size"] == 1040
        assert m["trainable_evaluator_parameters"] == 400921
        assert m["evaluator_parameters"] == 409249 and NET.stat().st_size == 4*409249
        assert m["training_only_predictor_parameters"] == 134224
        assert m["sha256"] == hash_file(NET) and not NET.with_suffix(".nnue.pred").exists()
        for key in ("training_games","training_positions","validation_positions","seed","epochs",
                    "batch","horizon","mask_fraction","temporal_weight","explicit_per_side","selection"):
            assert m[key] == b[key], key
        configs = [net.parent/"config.json" for net in (NETS[BIG], NET)]
        old, new = (json.loads(p.read_bytes()) for p in configs)
        for key in ("train_hashes","validation_hashes","source_hashes"):
            assert old[key] == new[key], key
        files.update([NET, manifest, *configs])
    hashes = {rel(p):hash_file(p) for p in sorted(files)}
    for k in hashes.keys() & src["sha256"].keys():
        assert hashes[k] == src["sha256"][k], k
    return src, hashes


def summarize(rows):
    n = len(rows)
    draws = np.random.default_rng(SEED).integers(n, size=(BOOT, n))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1), [.025,.975]).round(5).tolist()
    def avg(x):
        return round(float(x.mean()), 5)
    means, stats = {}, {}
    for k in (BIG, LARGE):
        data = [r["players"][k] for r in rows]
        x = stats[k] = {f:np.asarray([a[f] for a in data]) for f in data[0]}
        m = means[k] = dict(match_pct=avg(x["match"]*100))
        for label,f in (("acpl","loss_cp"), ("forced_acpl","forced_loss_cp"), ("mean_depth","depth"),
                        ("mean_nodes","nodes"), ("mean_uci_ms","uci_ms"), ("mean_wall_ms","wall_ms"),
                        ("mean_calls","calls")):
            m[label] = avg(x[f])
            m[label+"_95"] = ci(x[f])
    x, y = stats[BIG], stats[LARGE]
    d = x["loss_cp"] - y["loss_cp"]
    changed = x["move"] != y["move"]
    forced = y["forced_cp"] - x["forced_cp"]
    depth = y["depth"] - x["depth"]
    assert not d[~changed].any() and not forced[~changed].any()
    return means, [dict(earlier=BIG, later=LARGE, changed=int(changed.sum()),
        acpl_saved=avg(d), acpl_saved_95=ci(d), depth_added=avg(depth), depth_added_95=ci(depth),
        forced_cp_gain=avg(forced), forced_cp_gain_95=ci(forced),
        forced_better_10cp=int((forced>=10).sum()), forced_worse_10cp=int((forced<=-10).sum()))]


def run(src, hashes, net, out, check=False):
    smoke = net != NET
    engines = {BIG:src["engines"][BIG], LARGE:[rel(EXE), str(net) if smoke else rel(net), "tuned"]}
    sample = src["boards"][:4] if smoke else src["boards"]
    reused = sum(1+len(r["judge"]) for r in sample) - int(smoke)
    if check:
        saved = json.loads(out.read_bytes())
        rows = saved["boards"]
    else:
        rows = [dict(r, players={BIG:r["players"][BIG]}, judge=r["judge"].copy()) for r in sample]
        if smoke:
            # Exercise the missing-move Stockfish branch on the temporary copy.
            rows[0]["judge"].pop(rows[0]["players"][BIG]["move"])
        with ThreadPoolExecutor(JOBS) as pool:
            list(pool.map(lambda i:worker(i, rows, engines, [LARGE], None), range(JOBS)))
    if smoke:
        for r, old in zip(rows, sample, strict=True):
            assert r["judge"] == old["judge"] and r["players"][BIG] == old["players"][BIG]
            for f,v in r["players"][BIG].items():
                if f not in ("wall_ms","uci_ms"):
                    assert v == r["players"][LARGE][f], f
    else:
        audit(rows, src, [BIG,LARGE], engines, [BIG])
    means, pairs = summarize(rows)
    if not smoke:
        assert means[BIG] == src["means"][BIG]
    assert all(hash_file(ROOT/k) == v for k,v in hashes.items())
    total = sum(1+len(r["judge"]) for r in rows)
    result = dict(analysis_sha256=hash_file(Path(__file__)), sha256=hashes, positions=len(rows), jobs=JOBS,
        budget=BUDGET, threads_per_engine=1, player_hash_mb=16, judge="Stockfish 19", judge_options=OPTIONS,
        judge_nodes=JUDGE_NODES, cap=CAP, bootstrap=src["bootstrap"], engines=engines,
        reused_judge_searches=reused, judge_searches=total, cached=[BIG], measured=[LARGE],
        baseline_replay_count=0, method=src["method"], means=means, summary=pairs, boards=rows,
        notes="The 384 decisions, timings and existing judge scores come from controls384_million. "
              "Only missing moves receive new forced judgments. Both engines use tuned search and "
              "the 50/50 static rule blend without live forecasts. Historical timings depend on load. "
              "Paired intervals omit training-seed variation. This panel cannot establish Elo.")
    if check:
        assert result == saved
        print("Verified", out)
    else:
        out.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n", encoding="utf8")
    if not smoke:
        print(means, pairs, "new judge searches", total-reused)


def smoke_test(src, hashes):
    with TemporaryDirectory(prefix="large-quality-") as tmp:
        net, out = Path(tmp)/"padded.nnue", Path(tmp)/"smoke.json"
        f,b,h,o = np.split(np.fromfile(NETS[BIG],dtype="<f4"), [768*192,769*192,769*192+9*384])
        padded = [np.pad(f.reshape(768,192),((0,0),(328,0))), np.pad(b,(328,0)),
                  np.pad(h.reshape(9,2,192),((0,0),(0,0),(328,0))), o]
        np.concatenate([a.ravel() for a in padded]).astype("<f4").tofile(net)
        assert net.stat().st_size == 4*409249
        run(src, hashes, net, out)
        run(src, hashes, net, out, check=True)
        print("Four padded-384 decisions and one fresh Stockfish judgment match the cache.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    src, hashes = setup(args.smoke)
    if args.smoke:
        smoke_test(src, hashes)
    else:
        run(src, hashes, NET, OUT, args.check)
