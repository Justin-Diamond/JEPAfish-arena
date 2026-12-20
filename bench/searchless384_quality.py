"""Compare greedy successor scoring and latent forecasts on 500 matched boards.

Run .venv/Scripts/python.exe -B -u bench/searchless384_quality.py first. Add
--multi to reuse its choices and judgments and append only the six-horizon arm.
--check verifies the corresponding result without running engines. --smoke uses
four boards in a temporary directory. Interrupted runs reuse saved checkpoints.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import chess.engine
import numpy as np

from controls384_quality import (
    ROOT, MILLION, BIG, BENCH, NETS, BUDGET, COUNT, BOOT, SEED, CAP, JUDGE_NODES,
    STOCKFISH, OPTIONS, hash_file, evaluate, loss, rel,
)
from run import snapshot
from speed import read, send

OUT = ROOT / "runs/super384/searchless-quality.json"
MULTI_OUT = OUT.with_name("oracle-quality.json")
EXE = ROOT / "engine/searchless384.exe"
JEPA, NNUE, ORACLE, MULTI = "greedyJepa", "greedyNnue", "oracle", "multioracle"
ARMS = {
    JEPA: (EXE, NETS[BIG], "greedy"),
    NNUE: (EXE, NETS[BENCH], "greedy"),
    ORACLE: (EXE, ROOT / "models/super384/live.nnue", "oracle"),
    MULTI: (ROOT / "engine/oracle384.exe", ROOT / "models/oracle384/live.nnue", "multioracle"),
}
HORIZONS = [2, 4, 6, 8, 10, 12]


def load(path):
    return json.loads(path.read_bytes())


def setup(multi):
    src = load(MILLION)
    assert src["judge"] == "Stockfish 19" and src["judge_options"] == OPTIONS and src["cap"] == CAP
    assert src["judge_nodes"] == JUDGE_NODES == 60000 and src["budget"] == BUDGET == 16000
    assert src["bootstrap"]["seed"] == SEED and src["bootstrap"]["draws"] == BOOT
    assert src["positions"] == COUNT == 500 == len(src["boards"]) == len({r["source"] for r in src["boards"]})
    assert src["engines"][BIG] == ["engine/jepa-384.exe", rel(NETS[BIG]), "tuned"]
    files = {MILLION, STOCKFISH, ROOT / "bench/single_quality.py", ROOT / "bench/controls384_quality.py",
             ROOT / "bench/acpl.py", ROOT / "bench/speed.py", ROOT / "engine/jepa-384.exe"}
    jepa, nnue = [load(NETS[k].with_suffix(".json")) for k in (BIG, BENCH)]
    assert nnue["mode"] == "baseline" and jepa["horizon"] == 4
    for k in ("training_games", "training_positions", "batch", "epochs", "seed", "selection", "initial_sha256"):
        assert jepa[k] == nnue[k], k
    configs = [NETS[k].parent / "config.json" for k in (BIG, BENCH)]
    a, b = map(load, configs)
    for k in ("train_hashes", "validation_hashes", "source_hashes"):
        assert a[k] == b[k]
    files.update(configs)
    for name, m in ((BIG, jepa), (BENCH, nnue)):
        assert m["training_games"] == 1000000 and m["size"] == 384 and m["explicit_per_side"] == 12
        assert m["trainable_evaluator_parameters"] == 148033 and m["sha256"] == hash_file(NETS[name])
        files.add(NETS[name].with_suffix(".json"))
    cached = [BIG, JEPA, NNUE, ORACLE] if multi else [BIG]
    fresh = [MULTI] if multi else [JEPA, NNUE, ORACLE]
    engines = {BIG: src["engines"][BIG]}
    for k in cached[1:] + fresh:
        exe, net, mode = ARMS[k]
        engines[k] = [rel(exe), rel(net), mode]
        files.update([exe, net])
        if k in (ORACLE, MULTI):
            assert hash_file(net) == jepa["sha256"]
            pred = net.with_suffix(".nnue.pred")
            files.add(pred)
            if k == ORACLE:
                assert hash_file(pred) == jepa["predictor_sha256"] and pred.stat().st_size == 49600*4
            else:
                assert pred.stat().st_size == (49600 + 6*64)*4
                files.add(net.with_suffix(".json"))
                meta = load(net.with_suffix(".json"))
                assert meta["sha256"] == jepa["sha256"] and meta["predictor_sha256"] == hash_file(pred)
                assert meta["horizons"] == HORIZONS and meta["predictor_parameters"] == 49984
    if multi:
        files.add(OUT)
    hashes = {rel(p): hash_file(p) for p in sorted(files)}
    for k in hashes.keys() & src["sha256"].keys():
        assert hashes[k] == src["sha256"][k], k
    if multi:
        prior = load(OUT)
        assert prior["positions"] == COUNT and prior["measured"] == [JEPA, NNUE, ORACLE]
        assert all(hashes[k] == h for k, h in prior["sha256"].items())
        assert prior["judge_options"] == OPTIONS and prior["judge_nodes"] == JUDGE_NODES
        for row, original in zip(prior["boards"], src["boards"], strict=True):
            audit(row, original, [BIG], cached)
        src = prior
    return src, dict(sha256=hashes, analysis_sha256=hash_file(Path(__file__)), cached=cached,
                     measured=fresh, engines=engines, regular_nodes=BUDGET, judge="Stockfish 19",
                     judge_options=OPTIONS, judge_nodes=JUDGE_NODES, cap=CAP, bootstrap=src["bootstrap"])


def start(stack, key):
    exe, net, mode = ARMS[key]
    p = stack.enter_context(subprocess.Popen([str(exe)], cwd=exe.parent, text=True,
                                             stdin=subprocess.PIPE, stdout=subprocess.PIPE))
    stack.callback(send, p, "quit")
    send(p, "uci")
    while read(p) != "uciok":
        pass
    for setting, value in (("Threads", 1), ("Model", net), ("Mode", mode)):
        send(p, f"setoption name {setting} value {value}")
    # Load any lazy predictor before measuring decisions.
    send(p, "position startpos")
    send(p, "go")
    while not read(p).startswith("bestmove "):
        pass
    return p


def trial(p, board):
    send(p, "ucinewgame")
    send(p, "position fen " + board.fen())
    send(p, "isready")
    assert read(p) == "readyok"
    sign = 1 if board.turn else -1
    scores, forecasts = {}, {}
    for command in ("go", "inspect"):
        info = meta = None
        t = perf_counter_ns()
        send(p, command)
        while True:
            line = read(p)
            if line.startswith("candidate "):
                _, move, mixed, neural, rules, *extra = line.split()
                assert command == "inspect" and move not in scores
                scores[move] = [-sign*int(neural), -sign*int(rules), sign*int(mixed)]
                if extra:
                    forecasts[move] = list(map(int, extra))
            elif line.startswith("info depth "):
                info = line.split()
            elif line.startswith("info string jepa "):
                meta = json.loads(line.removeprefix("info string jepa "))
            elif line.startswith("bestmove "):
                elapsed = (perf_counter_ns()-t)/1e6
                move = line.split()[1]
                break
        assert info and meta and all(int(info[info.index(k)+1]) == 0 for k in ("depth", "seldepth", "nodes"))
        assert info[info.index("pv")+1] == move
        assert sign*int(info[info.index("cp")+1]) == meta["chosen"]["blendedCp"]
        if command == "go":
            decision = dict(move=move, wall_ms=elapsed, nodes=0, depth=0, **meta)
        else:
            assert move == decision["move"] and all(decision[k] == v for k, v in meta.items())
    if forecasts:
        decision["forecastsWhiteCp"] = forecasts
    return dict(decision, scoresWhiteCp=scores)


def audit(row, old, cached, names):
    players = row["players"]
    assert set(players) == set(names)
    assert all(old[k] == row[k] for k in old.keys() - {"judge", "players"})
    assert all(players[k] == old["players"][k] for k in cached)
    assert all(row["judge"][m] == v for m, v in old["judge"].items())
    assert set(row["judge"]) == set(old["judge"]) | {v["move"] for v in players.values()}
    board = chess.Board(row["fen"])
    legal = {move.uci() for move in board.legal_moves}
    sign = 1 if board.turn else -1
    for m, judge in row["judge"].items():
        assert judge["move"] == m and abs(judge["cp"]) <= CAP and m in legal and judge["nodes"] > 0
    greedy = players[JEPA]["scoresWhiteCp"]
    for key, p in players.items():
        move = p["move"]
        assert move in legal and p["wall_ms"] > 0
        assert all(p[k] == v for k, v in loss(row, move).items())
        if key == BIG:
            assert p["nodes"] == BUDGET
            continue
        assert p["mode"] == ARMS[key][2] and p["depth"] == p["nodes"] == 0
        assert p["candidates"] == len(legal) and set(p["scoresWhiteCp"]) == legal
        assert p["predictions"] == len(legal) * {ORACLE:1, MULTI:6}.get(key, 0)
        if key != NNUE:
            assert p["blendCp"] == players[BIG]["blend_cp"]
        assert p["blendCp"][1] == players[BIG]["blend_cp"][1]
        scores = p["scoresWhiteCp"]
        for m, (cp, rules, total) in scores.items():
            assert rules == greedy[m][1] and int((cp + rules)/2) == total
        best = max(sign*v[2] for v in scores.values())
        tied = [m for m, v in scores.items() if sign*v[2] == best]
        assert len(tied) == p["ties"] and move == min(tied)
        chosen = p["chosen"]
        assert chosen["move"] == move and chosen["originPly"] == 1
        assert [chosen.get("forecastCp", chosen["currentCp"]), chosen["rulesCp"], chosen["blendedCp"]] == scores[move]
        if key in (ORACLE, MULTI):
            assert chosen["currentCp"] == greedy[move][0]
            if key == ORACLE:
                assert p["horizon"] == chosen["horizon"] == 4
            else:
                assert p["horizons"] == HORIZONS and set(p["forecastsWhiteCp"]) == legal
                assert chosen["forecastCps"] == p["forecastsWhiteCp"][move]
                for m, vector in p["forecastsWhiteCp"].items():
                    assert len(vector) == 6
                    total = sum(vector)
                    assert scores[m][0] == (1 if total >= 0 else -1)*((abs(total)+3)//6)
        else:
            assert "forecastCp" not in chosen


def measure(sample, config, path):
    rows = []
    if path.exists():
        checkpoint = load(path)
        assert checkpoint["config"] == config
        rows = checkpoint["boards"]
        for i, row in enumerate(rows):
            audit(row, sample[i], config["cached"], config["engines"])
    fresh = config["measured"]
    with ExitStack() as stack:
        engines = {k:start(stack, k) for k in fresh}
        sf = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH), cwd=STOCKFISH.parent, timeout=90))
        assert sf.id["name"] == "Stockfish 19"
        sf.configure(OPTIONS)
        for i in range(len(rows), len(sample)):
            old = sample[i]
            players = {k:old["players"][k] for k in config["cached"]}
            row = dict(old, judge=old["judge"].copy(), players=players)
            board = chess.Board(old["fen"])
            offset = i % len(fresh)
            for k in fresh[offset:] + fresh[:offset]:
                players[k] = trial(engines[k], board)
            for m in sorted({players[k]["move"] for k in fresh} - row["judge"].keys()):
                row["judge"][m] = evaluate(sf, board, JUDGE_NODES, board.parse_uci(m))
            for k in fresh:
                players[k].update(loss(row, players[k]["move"]))
            audit(row, old, config["cached"], config["engines"])
            rows.append(row)
            if len(rows) % 25 == 0 or len(rows) == len(sample):
                snapshot(path, dict(config=config, boards=rows))
                print("Checked", len(rows), "of", len(sample), flush=True)
    return rows


def summary(rows, names):
    n = len(rows)
    draws = np.random.default_rng(SEED).integers(n, size=(BOOT, n))
    def avg(x):
        return round(float(np.mean(x)), 5)
    def ci(x):
        return np.quantile(x[draws].mean(axis=1), [.025, .975]).round(5).tolist()
    results, arrays = {}, {}
    for k in names:
        records = [r["players"][k] for r in rows]
        x = arrays[k] = {f:np.array([p[f] for p in records]) for f in
                         ("move", "loss_cp", "forced_loss_cp", "forced_cp", "wall_ms", "match", "nodes", "depth")}
        ms = x["wall_ms"]
        m = results[k] = dict(acpl=avg(x["loss_cp"]), acpl95=ci(x["loss_cp"]),
            forcedAcpl=avg(x["forced_loss_cp"]), forcedAcpl95=ci(x["forced_loss_cp"]),
            matchPct=avg(x["match"]*100), nodes=avg(x["nodes"]), depth=avg(x["depth"]),
            meanWallMs=avg(ms), meanWallMs95=ci(ms), medianWallMs=round(float(np.median(ms)), 5),
            p95WallMs=round(float(np.quantile(ms, .95)), 5), comparisons={})
        if k != BIG:
            candidates = sum(p["candidates"] for p in records)
            calls = sum(p["predictions"] for p in records)
            m.update(totalCandidates=candidates, meanCandidates=candidates/n, totalPredictions=calls,
                     meanPredictions=calls/n, predictionsPerCandidate=calls/candidates,
                     meanUsPerCandidate=round(float(ms.sum())*1000/candidates, 5),
                     tiedBoards=sum(p["ties"] > 1 for p in records))
    for k, x in arrays.items():
        for base, y in arrays.items():
            if k == base:
                continue
            changed = x["move"] != y["move"]
            delta = x["loss_cp"] - y["loss_cp"]
            forced = x["forced_cp"] - y["forced_cp"]
            wall = x["wall_ms"] - y["wall_ms"]
            assert not delta[~changed].any() and not forced[~changed].any()
            results[k]["comparisons"][base] = dict(changed=int(changed.sum()), better=int((delta<0).sum()),
                worse=int((delta>0).sum()), delta=avg(delta), delta95=ci(delta),
                forcedCpGain=avg(forced), forcedCpGain95=ci(forced), wallMsDelta=avg(wall), wallMsDelta95=ci(wall))
    return dict(modes=results)


def run(source, config, out, check=False, smoke=False):
    sample = source["boards"][:4] if smoke else source["boards"]
    checkpoint = out.with_suffix(".partial.json")
    rows = load(out)["boards"] if check else measure(sample, config, checkpoint)
    for row, old in zip(rows, sample, strict=True):
        audit(row, old, config["cached"], config["engines"])
    stats = summary(rows, config["engines"])
    if not smoke:
        reference = load(MILLION)["means"][BIG]
        m = stats["modes"][BIG]
        assert m["acpl"] == reference["acpl"] and m["acpl95"] == reference["acpl_95"]
        assert m["meanWallMs"] == reference["mean_wall_ms"]
    assert hash_file(Path(__file__)) == config["analysis_sha256"]
    assert all(hash_file(ROOT / k) == v for k, v in config["sha256"].items())
    result = dict(config, positions=len(rows), summary=stats, boards=rows,
        reusedJudgeSearches=sum(1+len(r["judge"]) for r in sample),
        judgeSearches=sum(1+len(r["judge"]) for r in rows),
        notes="million384 is the cached 16k-node search. The other players enumerate every legal successor "
              "once per decision and never search replies. Oracle uses one four-ply forecast per successor. "
              "Multioracle, when present, averages six forecasts. Each retains the successor's actual piece-square "
              "score. scoresWhiteCp lists neural or forecast, rule and combined cp from White's perspective. "
              "A separate untimed inspection checks every candidate. Mean wall time covers UCI go to bestmove "
              "including communication after warm-up. Per-candidate cost divides that time by total candidates. "
              "Historical and fresh measurements can differ in machine load. Delta is this arm's ACPL minus the "
              "comparison arm's ACPL. Negative favors this arm. Forced cp gain is positive for a better move. "
              "95% intervals resample paired source games and omit training-seed and multiplicity adjustments. "
              "The panel measures move quality and cannot establish Elo.")
    if check:
        assert result == load(out)
        print("Verified", out)
    else:
        snapshot(out, result)
        assert load(out) == result
        checkpoint.unlink(missing_ok=True)
        print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--multi", action="store_true")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--smoke", action="store_true")
    args = cli.parse_args()
    src, cfg = setup(args.multi)
    if args.smoke:
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "smoke.json"
            run(src, cfg, dest, smoke=True)
            run(src, cfg, dest, check=True, smoke=True)
    else:
        dest = MULTI_OUT if args.multi else OUT
        dest.parent.mkdir(exist_ok=True)
        run(src, cfg, dest, check=args.check or dest.exists())
