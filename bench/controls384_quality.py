"""Compare 384 concept supervision and static rules at fixed search cost.

Run without options for the matched 48k 2x2. Then use --million for the two
labeled 1M settings, reusing the 48k decisions and their Stockfish cache.
Use --four for the 1M JEPA x concept supervision panel with the static rules
enabled throughout. It reuses the --million results if present.
Add --check to re-audit any result without launching engines.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

import chess.engine
import numpy as np

from dozen_quality import (ROOT, OUT as SOURCE, BOOT, SEED, COUNT, CAP, JUDGE_NODES,
    OPTIONS, STOCKFISH, hash_file, evaluate, start, search, loss, BUDGET, NAMED)

OUT = SOURCE.with_name("controls384_quality.json")
MILLION = SOURCE.with_name("controls384_million.json")
FOUR = SOURCE.with_name("controls384_four.json")
# The completed 48k panel predates the --four CLI. Keep its run metadata intact.
ORIGINAL_48K = "ab508b7262f33f0e766ffa86196b86c1adcf3fc1751b610025e4c06e37fa1a99"
NORMAL = ROOT / "engine/jepa-384.exe"
NEURAL = ROOT / "engine/jepa-norules384.exe"
JOBS = 2
BASE = "dozen384"
FREE = "unlabeled384"
BIG = "million384"
BENCH = "benchmark384"
BLIND = "blind_jepa384"
CONTROL = "blind_benchmark384"
MATCHED = [CONTROL, BLIND, BENCH, BIG]
NETS = {BASE: NAMED/"dozen384.nnue", FREE: NAMED/"unlabeled384.nnue",
        BENCH: ROOT/"models/benchmark384-million/benchmark.nnue",
        BLIND: ROOT/"models/blind-jepa384-million/blind-jepa.nnue",
        CONTROL: ROOT/"models/blind-benchmark384-million/blind-benchmark.nnue",
        BIG: ROOT/"models/dozen-million/dozen.nnue"}


def rel(path):
    return path.relative_to(ROOT).as_posix()


def setup(million, four=False, saved=None):
    source = OUT if million else SOURCE
    if four and (rel(MILLION) in saved["sha256"] if saved else MILLION.is_file()):
        source = MILLION
    src = json.loads(source.read_bytes())
    generator = ROOT/"bench/dozen_quality.py" if source == SOURCE else Path(__file__).resolve()
    assert (src["analysis_sha256"] == hash_file(generator) or
            (source == OUT and src["analysis_sha256"] == ORIGINAL_48K))
    assert src["judge_options"] == OPTIONS and src["cap"] == CAP
    assert src["judge_nodes"] == JUDGE_NODES == 60000 and src["budget"] == BUDGET == 16000
    assert src["bootstrap"]["seed"] == SEED and src["bootstrap"]["draws"] == BOOT
    assert src["engines"][BASE] == [rel(NORMAL), rel(NETS[BASE]), "tuned"]
    assert src["judge_searches"] == sum(1 + len(r["judge"]) for r in src["boards"])
    families = MATCHED if four else [FREE, BASE] + ([BIG] if million else [])
    engines = {}
    files = {source, generator, STOCKFISH, NORMAL,
             ROOT/"bench/presearch_quality.py", ROOT/"bench/single_quality.py",
             ROOT/"bench/speed.py", ROOT/"bench/acpl.py"}
    if not four:
        files.update([NEURAL, ROOT/"engine/norules384.py"])
    ref = json.loads(NETS[BIG if four else BASE].with_suffix(".json").read_bytes())
    assert ref["explicit_per_side"] == 12
    for name in families:
        net = NETS[name]
        manifest = net.with_suffix(".json")
        meta = json.loads(manifest.read_bytes())
        files.update([net, manifest])
        assert meta["training_games"] == (1000000 if name in MATCHED else 48000)
        assert meta["evaluator_parameters"] == 151113 and net.stat().st_size == 4*151113
        assert not net.with_suffix(".nnue.pred").exists() and meta["sha256"] == hash_file(net)
        assert meta["width_per_side"] == 192 and meta["initial_sha256"] == ref["initial_sha256"]
        if four:
            labels = name in (BENCH, BIG)
            assert meta["explicit_per_side"] == (12 if labels else 0)
            assert meta["trainable_evaluator_parameters"] == 148033
            if name != BIG:
                assert meta["mode"] == ("jepa" if name == BLIND else "baseline")
                assert meta["concept_supervision"] is labels and meta["concept_outputs_valid"] is labels
            for key in ("training_positions","seed","batch","epochs"):
                assert meta[key] == ref[key]
        elif name == FREE:
            assert meta["concept_supervision"] is False and meta["explicit_per_side"] == 0
            assert meta["control_sha256"] == ref["sha256"]
            for key in ("training_positions","seed","batch","epochs","horizon","mask_fraction",
                        "temporal_weight","trainable_evaluator_parameters"):
                assert meta[key] == ref[key]
        else:
            assert meta["explicit_per_side"] == 12
        if not four:
            engines[name+"_neural"] = [rel(NEURAL), rel(net), "tuned"]
        engines[name] = [rel(NORMAL), rel(net), "tuned"]
    hashes = {rel(p): hash_file(p) for p in sorted(files)}
    if four:
        assert len({hashes[rel(NETS[k])] for k in MATCHED}) == 4
    for k, value in src["sha256"].items():
        if k in hashes:
            assert hashes[k] == value, k
    cached = [k for k in src["engines"] if k in engines]
    if four:
        assert cached == ([BIG] if source == MILLION else [])
    else:
        assert cached == (list(src["engines"]) if million else [BASE])
    assert all(engines[k] == src["engines"][k] for k in cached)
    fresh = [k for k in engines if k not in cached]
    return src, families, engines, cached, fresh, hashes


def worker(index, rows, engines, fresh, replay_key):
    with ExitStack() as stack:
        active = {}
        for k in fresh + ([replay_key] if replay_key else []):
            exe, net, mode = engines[k]
            active[k] = start(stack, ROOT/exe, ROOT/net, mode, 16)
        sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
            str(STOCKFISH), cwd=str(STOCKFISH.parent), timeout=90))
        assert sf.id["name"] == "Stockfish 19"
        sf.configure(OPTIONS)
        for i in range(index, len(rows), JOBS):
            row = rows[i]
            board = chess.Board(row["fen"])
            players = row["players"]
            if replay_key and i % 25 == 0:
                replay = search(active[replay_key], board, "off")
                assert all(replay[f] == players[replay_key][f] for f in
                           ("move","nodes","depth","calls","blend_cp")), i
            j = i % len(fresh)
            for key in fresh[j:]+fresh[:j]:
                players[key] = search(active[key], board, "off")
            for move in sorted({players[k]["move"] for k in fresh} - row["judge"].keys()):
                row["judge"][move] = evaluate(sf, board, JUDGE_NODES, chess.Move.from_uci(move))
            for k in fresh:
                players[k].update(loss(row, players[k]["move"]))
            if index == 0 and i % 100 == 0:
                print("Reached position", i+1, flush=True)


def audit(rows, src, families, engines, cached):
    assert len(rows) == COUNT == 500 == len({r["source"] for r in rows})
    for old, r in zip(src["boards"], rows, strict=True):
        players = r["players"]
        assert set(players) == set(engines)
        assert all(old[k] == r[k] for k in old.keys() - {"players","judge"})
        assert all(players[k] == old["players"][k] for k in cached)
        assert all(r["judge"][m] == v for m,v in old["judge"].items())
        assert set(r["judge"]) == set(old["judge"]) | {a["move"] for a in players.values()}
        b = chess.Board(r["fen"])
        for a in players.values():
            assert b.parse_uci(a["move"]) in b.legal_moves
            assert 0 < a["nodes"] <= BUDGET and a["calls"] == 0
            assert all(a[f] == v for f,v in loss(r, a["move"]).items())
        for k in families:
            cp, rules, total = players[k]["blend_cp"]
            assert total == int((cp + rules)/2)
            assert rules == old["players"][BASE]["blend_cp"][1]
            if k+"_neural" in engines:
                assert players[k+"_neural"]["blend_cp"] == [cp, rules, cp]


def summarize(rows, engines):
    draws = np.random.default_rng(SEED).integers(COUNT, size=(BOOT, COUNT))
    def ci(x):
        return np.quantile(x[draws].mean(axis=1), [.025,.975]).round(5).tolist()
    def avg(x):
        return round(float(x.mean()), 5)
    means, stats, pairs = {}, {}, []
    for k in engines:
        data = [r["players"][k] for r in rows]
        x = stats[k] = {f:np.asarray([a[f] for a in data]) for f in data[0]}
        m = means[k] = dict(match_pct=avg(x["match"]*100))
        for label,f in (("acpl","loss_cp"), ("forced_acpl","forced_loss_cp"), ("mean_depth","depth"),
                        ("mean_nodes","nodes"), ("mean_uci_ms","uci_ms"), ("mean_wall_ms","wall_ms"),
                        ("mean_calls","calls")):
            m[label] = avg(x[f])
            m[label+"_95"] = ci(x[f])
        print(k, m["acpl"], m["match_pct"], m["mean_depth"], m["mean_wall_ms"], flush=True)
    for a,b in combinations(engines, 2):
        x,y = stats[a],stats[b]
        d = x["loss_cp"] - y["loss_cp"]
        changed = x["move"] != y["move"]
        forced = y["forced_cp"] - x["forced_cp"]
        depth = y["depth"] - x["depth"]
        assert not d[~changed].any() and not forced[~changed].any()
        pairs.append(dict(earlier=a, later=b, changed=int(changed.sum()),
            acpl_saved=avg(d), acpl_saved_95=ci(d), depth_added=avg(depth), depth_added_95=ci(depth),
            forced_cp_gain=avg(forced), forced_cp_gain_95=ci(forced),
            forced_better_10cp=int((forced>=10).sum()), forced_worse_10cp=int((forced<=-10).sum())))
    if BENCH in engines:
        labeled = stats[BENCH]["loss_cp"] - stats[BIG]["loss_cp"]
        blind = stats[CONTROL]["loss_cp"] - stats[BLIND]["loss_cp"]
        jepa = stats[BLIND]["loss_cp"] - stats[BIG]["loss_cp"]
        nnue = stats[CONTROL]["loss_cp"] - stats[BENCH]["loss_cp"]
        contrasts = {"jepa_with_labels":labeled, "jepa_without_labels":blind,
                     "labels_with_jepa":jepa, "labels_without_jepa":nnue,
                     "jepa_average":(labeled+blind)/2, "labels_average":(jepa+nnue)/2,
                     "extra_jepa_gain_with_labels":labeled-blind}
        return means, pairs, {k:dict(acpl_saved=avg(x), acpl_saved_95=ci(x)) for k,x in contrasts.items()}
    labels_rules = stats[FREE]["loss_cp"] - stats[BASE]["loss_cp"]
    labels_neural = stats[FREE+"_neural"]["loss_cp"] - stats[BASE+"_neural"]["loss_cp"]
    rules_labeled = stats[BASE+"_neural"]["loss_cp"] - stats[BASE]["loss_cp"]
    rules_unlabeled = stats[FREE+"_neural"]["loss_cp"] - stats[FREE]["loss_cp"]
    contrasts = {"labels_with_rules":labels_rules, "labels_without_rules":labels_neural,
                 "rules_with_labels":rules_labeled, "rules_without_labels":rules_unlabeled,
                 "labels_average":(labels_rules+labels_neural)/2,
                 "rules_average":(rules_labeled+rules_unlabeled)/2,
                 "extra_label_gain_with_rules":labels_rules-labels_neural}
    effects = {k:dict(acpl_saved=avg(x), acpl_saved_95=ci(x)) for k,x in contrasts.items()}
    return means, pairs, effects


def main():
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--million", action="store_true")
    mode.add_argument("--four", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    began = monotonic()
    out = FOUR if args.four else MILLION if args.million else OUT
    saved = json.loads(out.read_bytes()) if args.check else None
    src, families, engines, cached, fresh, hashes = setup(args.million, args.four, saved)
    replay_key = (BIG if args.four else BASE) if cached else None
    if args.check:
        rows = saved["boards"]
    else:
        rows = [dict(r, players={k:r["players"][k] for k in cached}, judge=r["judge"].copy())
                for r in src["boards"]]
        print("Cached", *cached, "measuring", *fresh, flush=True)
        with ThreadPoolExecutor(JOBS) as pool:
            list(pool.map(lambda i:worker(i, rows, engines, fresh, replay_key), range(JOBS)))
    audit(rows, src, families, engines, cached)
    means, pairs, effects = summarize(rows, engines)
    assert all(means[k] == src["means"][k] for k in cached)
    assert all(hash_file(ROOT/k) == v for k,v in hashes.items())
    total = sum(1+len(r["judge"]) for r in rows)
    result = dict(analysis_sha256=hash_file(Path(__file__)), sha256=hashes, positions=COUNT, jobs=JOBS,
        budget=BUDGET, threads_per_engine=1, player_hash_mb=16, judge="Stockfish 19", judge_options=OPTIONS,
        judge_nodes=JUDGE_NODES, cap=CAP, bootstrap=src["bootstrap"], engines=engines,
        reused_judge_searches=src["judge_searches"], judge_searches=total,
        cached=cached, measured=fresh, baseline_replay_count=len(range(0, COUNT, 25)) if replay_key else 0,
        method=src["method"], means=means, summary=pairs, effects_48k=effects, boards=rows,
        notes="Suffix _neural removes the static rule blend only. Both training arms use value and "
              "masked JEPA losses. Only dozen384 and million384 receive the 12 concept targets. "
              "No live forecasts. All decisions use tuned search. Cached times are historical. "
              "Positive effects are ACPL saved by enabling a factor. The interaction subtracts the "
              "label gain without rules from that with rules. The 1M training schedule also differs. "
              "Intervals are paired by source game, without multiplicity correction. They omit "
              "training-seed uncertainty. This panel measures move quality and cannot establish Elo.")
    if args.four:
        result["effects_1m"] = result.pop("effects_48k")
        result["notes"] = (
            "All four 1M evaluators share tuned search, 16k nodes, and the 50/50 neural and static "
            "material and piece placement blend. No live forecasts. All receive value supervision. "
            "million384 and blind_jepa384 also use JEPA training. The blind models omit concept supervision. "
            "Positive effects are ACPL saved by enabling a factor. The interaction subtracts the JEPA "
            "gain without labels from that with labels. Cached times are historical. Paired intervals "
            "omit training-seed uncertainty and have no multiplicity correction. This panel cannot establish Elo.")
    if args.check:
        if out == OUT and saved["analysis_sha256"] == ORIGINAL_48K:
            result["analysis_sha256"] = ORIGINAL_48K
        assert result == saved
        print("Verified", out)
    else:
        out.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n", encoding="utf8")
    print("New judge searches", total-src["judge_searches"], "elapsed", round(monotonic()-began,1))


if __name__ == "__main__":
    main()
