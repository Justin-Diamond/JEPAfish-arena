"""Verify a completed local match against OpenBench's served PGNs and database."""
from __future__ import annotations

import argparse
import bz2
import io
import json
import re
import sqlite3
import tarfile
from collections import Counter
from decimal import Decimal

import chess.pgn
import requests
from openbench_local import SERVER, URL
from run import RUNS, STRUCTURAL_MODELS


def check(condition, message):
    if not condition:
        raise ValueError(message)


def audit_clock(cfg, game, frames, start, sides, final, stats):
    """Rebuild both Fischer clocks from wall time. Only played moves earn increments."""
    h = game.headers
    i = h["Round"]
    check(h.get("TimeControl") == cfg["tc"] == cfg["base_tc"] == cfg["clock"],
          f"Wrong time control in game {i}")
    initial, inc = (Decimal(s) * 1_000_000_000 for s in cfg["clock"].split("+"))
    check(initial == cfg["initial_ns"] > 0 and inc == cfg["inc_ns"] >= 0,
          f"Inconsistent Fischer settings in game {i}")
    clocks = [int(initial)] * 2
    margin = cfg.get("time_margin_ns", 0)
    check(type(margin) is int and (margin == 0 or 0 < margin < inc),
          "Invalid time margin")
    last = [{}, {}]
    for ply, node in enumerate(game.mainline()):
        where = f"game {i}, ply {ply}"
        check("flag" not in frames[ply], f"Play continued after flag in {where}")
        comment = " ".join(node.comments) if hasattr(node, "comments") else node.comment
        if ply < start:
            check("[%clk" not in comment and frames[ply]["engines"] == last,
                  f"Book move used clock in {where}")
            continue
        color = ply % 2
        side = sides[color]
        entry = frames[ply]["engines"][color]
        last[color] = entry
        check(frames[ply]["engines"] == last, f"Carried report changed in {where}")
        elapsed = entry.get("wallNs")
        check(type(elapsed) is int and 0 < elapsed < clocks[color] + margin, f"Invalid move time in {where}")
        clocks[color] += int(inc) - elapsed
        check(entry.get("clockNs") == clocks[color], f"Incorrect remaining clock in {where}")
        # PGN records the post-increment clock truncated to whole milliseconds.
        clock = node.clock()
        check(comment.count("[%clk") == 1 and clock is not None
              and round(clock * 1000) == clocks[color] // 1_000_000, f"Wrong PGN clock in {where}")
        stats[side + "_moves"] += 1
        stats[side + "_wall_ns"] += elapsed
        stats[side + "_uci_ms"] += entry.get("timeMs", 0)
        stats[side + "_nodes"] += entry.get("nodes", 0)
        if "nodes" not in entry:
            stats[side + "_missing_nodes"] += 1
        if "depth" in entry:
            stats[side + "_depth_sum"] += entry["depth"]
            stats[side + "_depth_count"] += 1

    check(frames[-1]["engines"] == last, f"Unexpected terminal report in game {i}")
    if h["Termination"] != "time forfeit":
        check("flag" not in frames[-1], f"Unexpected flag in game {i}")
        return
    color = int(final.turn == chess.BLACK)
    side = sides[color]
    flag = frames[-1].get("flag")
    check(isinstance(flag, dict) and flag.get("side") == side, f"Wrong flagged player in game {i}")
    elapsed = flag.get("wallNs")
    check(type(elapsed) is int and elapsed >= clocks[color] + margin
          and flag.get("overNs") == elapsed - clocks[color], f"Invalid flag time in game {i}")
    check(final.ply() < cfg["max_plies"] and not final.is_game_over()
          and not final.is_repetition(3) and not final.is_fifty_moves(), f"Flag after game end in game {i}")
    result = "1/2-1/2" if final.has_insufficient_material(not final.turn) else ("0-1", "1-0")[color]
    check(h["Result"] == result, f"Incorrect result on time in game {i}")
    stats[side + "_flags"] += 1


def audit_clock_pairs(manifest, pairs, scores, db):
    totals = Counter()
    check(len(manifest["pairs"]) == len(pairs), "Wrong count of Fischer pairs")
    for index, (record, stats) in enumerate(zip(manifest["pairs"], pairs)):
        check(record["dev_points"] == [scores[index * 2 + n] / 2 for n in (1, 2)],
              f"Wrong scores for pair {index + 1}")
        for side in ("dev", "base"):
            stats[side + "_time"] = max(1, round(stats[side + "_wall_ns"] / 1_000_000))
            for key in ("wall_ns", "time", "uci_ms", "nodes", "moves", "depth_sum",
                        "depth_count", "flags", "missing_nodes"):
                field = side + "_" + key
                check(record.get(field, 0 if key == "missing_nodes" else None) == stats[field],
                      f"Wrong {field} for pair {index + 1}")
        totals.update(stats)
    actual = db.execute(
        "SELECT SUM(timeloss), SUM(dev_time), SUM(base_time), SUM(dev_nodes), SUM(base_nodes) "
        "FROM OpenBench_result WHERE test_id=?", (manifest["results"]["id"],)
    ).fetchone()
    check(actual == (totals["dev_flags"] + totals["base_flags"], totals["dev_time"],
                     totals["base_time"], totals["dev_nodes"], totals["base_nodes"]),
          "OpenBench time losses, wall time or node count mismatch")


def expected_horizon(board, model):
    """Replicate the UCI selector from legal moves, independently of its output."""
    if model == "fixed6.nnue":
        return 6
    if model not in ("flex.nnue", "flex6.nnue", "large-fish.nnue", "JEPAfish-v1.nnue", "JEPA-first.nnue"):
        return 4
    default = 4 if model == "flex.nnue" else 6
    captures = 0
    if board.is_check():
        return default - 2
    for move in board.legal_moves:
        captures += board.is_capture(move)
        if move.promotion or captures >= 4:
            return default - 2
    return 8 if not captures else default


def audit(test_id):
    manifest = json.loads((RUNS / f"match-{test_id}.json").read_text(encoding="utf8"))
    results = manifest["results"]
    cfg = manifest["config"]
    check(not results["error"] and results["games"] == cfg["games"], "Incomplete match")
    timed = bool(cfg.get("clock"))
    check(timed == ("+" in cfg["tc"]), "Missing or inconsistent Fischer clock")
    if timed:
        check(results["id"] == test_id and results["tc"] == cfg["tc"], "Wrong Fischer match")
        clock_pairs = [Counter() for _ in range(cfg["games"] // 2)]
    with requests.Session() as http:
        http.trust_env = False
        response = http.get(f"{URL}/api/pgns/{test_id}/", timeout=30)
        response.raise_for_status()
    if response.content.startswith(b"{"):
        raise RuntimeError(response.json().get("error", "Expected a completed PGN archive"))
    scores, terminations = {}, Counter()
    reports = 0
    starts = {}
    with tarfile.open(fileobj=io.BytesIO(response.content)) as archive:
        for part in archive:
            if not part.isfile():
                continue
            text = bz2.decompress(archive.extractfile(part).read()).decode("utf8")
            for pgn in re.split(r'(?m)(?=^\[Event ")', text):
                if not pgn.strip():
                    continue
                game = chess.pgn.read_game(io.StringIO(pgn))
                check(game and not game.errors, "Invalid PGN")
                h = game.headers
                i = int(h["Round"])
                check(1 <= i <= cfg["games"], f"Invalid round {i}")
                check(i not in scores, f"Duplicate round {i}")
                replay = json.loads((RUNS / "replays" / f"{test_id}-{i}.json").read_text(encoding="utf8"))
                check(pgn.strip() == replay["pgn"].strip(), f"PGN mismatch in round {i}")
                frames = replay["frames"]
                moves = list(game.mainline_moves())
                check(len(frames) == len(moves) + 1, f"Missing frames in round {i}")
                sides = ["base", "dev"] if i % 2 == 0 else ["dev", "base"]
                check([h["White"], h["Black"]] == [cfg[s + "_label"] for s in sides], "Wrong players")
                check(h["SearchLimit"] == cfg["tc"], "Wrong search limit")
                if cfg.get("base_tc", cfg["tc"]) != cfg["tc"]:
                    by_side = {"dev": cfg["tc"], "base": cfg["base_tc"]}
                    check([h["WhiteLimit"], h["BlackLimit"]] == [by_side[s] for s in sides],
                          "Wrong depth assignment")
                start = None
                board = game.board()
                for ply, frame in enumerate(frames[:-1]):
                    if ply:
                        board.push(moves[ply - 1])
                    e = frame["engines"][ply % 2]
                    if start is None:
                        if not e:
                            continue
                        start = ply
                    check(e.get("ply") == ply, f"Missing report in game {i}, ply {ply}")
                    side = sides[ply % 2]
                    check(e["mode"] == cfg[side + "_mode"], "Unexpected UCI mode")
                    if cfg.get(side + "_engine"):
                        check(not {"current", "forecast", "conceptSet", "breakdown", "staticCp"} & e.keys(),
                              "Unexpected external JEPA readings")
                        reports += 1
                        continue
                    check(len(e["current"]) == 4, "Missing concepts")
                    model = cfg[side + "_model"]
                    if cfg.get("engine") in {"jepa-single.exe","jepa-drift.exe"}:
                        if e["mode"]=="tuned":
                            check(e["predictions"]==0, "Disabled predictor affected this search")
                        else:
                            check(e["mode"] in ("fixedsix","foresight","drift"), "Unexpected single mode")
                            legal=list(board.legal_moves)
                            caps=sum(board.is_capture(m) for m in legal)
                            danger=board.is_check() or any(m.promotion for m in legal) or caps>=4
                            horizon=6 if e["mode"]=="fixedsix" else 4 if danger else 8 if caps<=1 else 6
                            if e["mode"]=="drift":
                                check(e["calibrationForecasts"]==1, "Wrong calibration forecast count")
                                d=e["driftMse"]
                                horizon=8 if d<=0.0009580397494134589 else 4 if d>=0.002437420366288793 else 6
                            check(e["horizon"]==horizon and e["predictions"]==len(legal),
                                  f"Single predictor mismatch in game {i}, ply {ply}")
                            check(abs(e["forecastBiasCp"])<=16, "Excessive forecast correction")
                    if cfg.get("engine") in ("jepa-presearch.exe","jepa-order384.exe"):
                        mode=e["mode"]
                        check(mode in ("tuned","ordering","order6","foresight"),"Bad preprocessing mode")
                        legal=list(board.legal_moves)
                        captures=sum(board.is_capture(m) for m in legal)
                        danger=board.is_check() or any(m.promotion for m in legal) or captures>=4
                        horizon=6 if mode=="order6" else 4 if danger else 8 if captures<=1 else 6
                        num=0 if mode=="tuned" else len(legal) if mode=="foresight" else sum(
                            not m.promotion and not board.is_capture(m) for m in legal)
                        check(e["predictions"]==num,"Bad pre-search forecast count")
                        check(mode=="tuned" or e["horizon"]==horizon,"Bad pre-search horizon")
                        check(abs(e["forecastBiasCp"])<=16 if mode=="foresight" else not e.get("forecastBiasCp"),
                              "Unexpected root correction")
                    if model in STRUCTURAL_MODELS:
                        check(e.get("conceptSet") == "structural", "Mislabeled structural concepts")
                    else:
                        check("conceptSet" not in e, "Unexpected structural concepts")
                    if side + "_add" in manifest["sha256"] and e["mode"] == "plain":
                        parts = e.get("breakdown", [])
                        check(
                            len(parts) == 5 and all(type(v) is int for v in parts)
                            and sum(parts) == e.get("staticCp"),
                            "Invalid additive score",
                        )
                        if model in ("concepts.nnue", "structural-only.nnue"):
                            check(parts[4] == 0, "Nonzero residual in control")
                    native = cfg.get("dev_native", cfg.get("engine")) if side == "dev" else cfg.get("engine")
                    if native in ("searchless384.exe","oracle384.exe"):
                        mode=e["mode"]
                        check(mode in {"greedy","oracle","multioracle"}, "Unknown one-ply policy")
                        check(e["nodes"]==e["depth"]==0, "Expected no search")
                        check(e["candidates"]==board.legal_moves.count(), "Incorrect candidate count")
                        check(e["predictions"]=={"greedy":0,"oracle":1,"multioracle":6}[mode]*e["candidates"],
                              "Forecast count mismatch")
                        chosen=e["chosen"]
                        check(chosen["move"]==moves[ply].uci() and chosen["originPly"]==1, "Wrong candidate")
                        if mode!="greedy":
                            check(side+"_pred" in manifest["sha256"], "Missing predictor hash")
                            if mode=="oracle":check(e["horizon"]==4, "Wrong horizon")
                            else:
                                check(e["horizons"]==[2,4,6,8,10,12], "Wrong horizons")
                                vals=chosen["forecastCps"]
                                check(len(vals)==6 and abs(sum(vals)/6-chosen["forecastCp"])<=.5, "Wrong mean")
                        neural=chosen["currentCp"] if mode=="greedy" else chosen["forecastCp"]
                        check(chosen["blendedCp"]==int((neural+chosen["rulesCp"])/2), "Wrong one-ply score")
                    elif native == "super384.exe":
                        mode = e["mode"]
                        check(mode in ("fixed","tuned") or side + "_pred" in manifest["sha256"], "Missing predictor hash")
                        check(mode in {"tuned", "fixed", "super", "classic4"}, "Unknown search")
                        calls = {"super": 1, "classic4": board.legal_moves.count()}.get(mode, 0)
                        check(e["predictions"] == calls, "Incorrect live forecast count")
                        check(e.get("horizon") == (4 if calls else None), "Incorrect forecast distance")
                        check(e["failLow"] + e["failHigh"] == e["retries"] <= e["attempts"], "Incorrect retries")
                        width = 40 if mode == "fixed" else 0
                        if mode == "super":
                            drift = e["driftMse"]
                            check(0 <= drift <= 1, "Invalid forecast drift")
                            width = 20 if drift <= .0008 else 60 if drift >= .0028 else 40
                        check(e["windowCp"] == width, "Incorrect aspiration window")
                        check(width or not e["attempts"], "Unexpected narrow window")
                        check(abs(e["forecastBiasCp"]) <= 16 if mode == "classic4" else not e.get("forecastBiasCp"),
                              "Unexpected Super JEPAfish score correction")
                    elif side + "_pred" in manifest["sha256"]:
                        check(len(e["forecast"]) == 4, "Missing forecast")
                        if model in {"arena.nnue", "flex.nnue", "flex6.nnue", "large-fish.nnue", "JEPAfish-v1.nnue", "fixed6.nnue", "JEPA-first.nnue"}:
                            check(e.get("horizon") == expected_horizon(board, model),
                                  f"Unexpected forecast horizon in game {i}, ply {ply}")
                        if model == "JEPA-first.nnue":
                            chosen = e["chosen"]
                            check(chosen["move"] == moves[ply].uci(), "Selected move differs from PGN")
                            check(chosen["horizon"] == e["horizon"] and chosen["originPly"] == 1,
                                  "Forecast origin or horizon mismatch")
                            count = board.legal_moves.count() if e["mode"] == "foresight" else 0
                            check(e["predictions"] == count, "Forecast count mismatch")
                            for src in (e, chosen):
                                for label in ("current", "forecast"):
                                    check(len(src[label]) == 4 and all(len(pair) == 2 for pair in src[label]),
                                          "Expected four pairs of concept values")
                    if "blendCp" in e:
                        neural, handcrafted, total = e["blendCp"]
                        check(int((neural + handcrafted) / 2) == total,
                              f"Unexpected current score in game {i}, ply {ply}")
                    reports += 1
                key = (i - 1) // 2
                if timed and start is None and h["Termination"] == "time forfeit":
                    start = len(moves)  # A player can flag on the first move out of book.
                check(start is not None, f"Missing all reports for game {i}")
                check(not cfg.get("no_adjudication") or h["Termination"] != "adjudicated",
                      f"Unexpected score adjudication in game {i}")
                final = game.end().board()
                if timed:
                    audit_clock(cfg, game, frames, start, sides, final, clock_pairs[key])
                if h["Termination"] == "time forfeit":
                    check(timed, f"Time forfeit without Fischer clock in game {i}")
                elif h["Termination"] == "ply limit":
                    check(len(moves) >= cfg["max_plies"] and h["Result"] == "1/2-1/2",
                          f"Invalid ply-limit draw in game {i}")
                elif h["Termination"] != "adjudicated":
                    outcome = final.outcome(claim_draw=True)
                    check(outcome and outcome.result() == h["Result"],
                          f"Invalid terminal result in game {i}")
                prefix = tuple(moves[:start])
                check(prefix == starts.setdefault(key, prefix), "Mismatched pair opening")
                terminations[h["Termination"]] += 1
                value = {"1-0": 2, "1/2-1/2": 1, "0-1": 0}[h["Result"]]
                scores[i] = value if i % 2 else 2 - value
    check(len(scores) == cfg["games"], "Wrong game count")
    tri = [list(scores.values()).count(i) for i in range(3)]
    pairs = [scores[i] + scores[i + 1] for i in range(1, len(scores), 2)]
    penta = [pairs.count(i) for i in range(5)]
    db = sqlite3.connect((SERVER / "db.sqlite3").as_uri() + "?mode=ro", uri=True)
    try:
        rows = db.execute(
            "SELECT losses,draws,wins,LL,LD,DD,DW,WW FROM OpenBench_test WHERE id=?",
            (test_id,),
        ).fetchone()
        actual_limits = db.execute(
            "SELECT dev_time_control,base_time_control FROM OpenBench_test WHERE id=?", (test_id,)
        ).fetchone()
        check(actual_limits == (cfg["tc"], cfg.get("base_tc", cfg["tc"])), "OpenBench limits mismatch")
        if timed:
            audit_clock_pairs(manifest, clock_pairs, scores, db)
        for side in ("dev", "base"):
            if not cfg.get(side + "_engine"):
                continue
            opponent = db.execute(
                f"SELECT b.name,b.sha,t.{side}_engine,t.{side}_options,t.{side}_time_control "
                f"FROM OpenBench_test t JOIN OpenBench_engine b ON b.id=t.{side}_id WHERE t.id=?",
                (test_id,),
            ).fetchone()
            settings = {"Threads": 1, **cfg[side + "_config"]}
            if side == "dev":
                settings.setdefault("Hash", 0)
            option_text = " ".join(
                f"{k}={str(v).lower() if isinstance(v, bool) else v}" for k, v in settings.items()
            )
            check(opponent == (
                cfg[side + "_label"], manifest["sha256"][side],
                cfg[side + "_uci"].get("name", cfg[side + "_engine"].rsplit(".", 1)[0])[:64],
                option_text, cfg["tc"],
            ), f"External {side} opponent or settings mismatch")
    finally:
        db.close()
    check(list(rows) == tri + penta, "Score mismatch")
    check(penta == results["penta"], "Manifest mismatch")
    print(f"#{test_id} verified {len(scores)} legal games, {len(starts)} paired starts,"
          f" {reports} position reports. W/D/L {tri[::-1]}. {dict(terminations)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test_ids", nargs="+", type=int)
    for test_id in parser.parse_args().test_ids:
        audit(test_id)

