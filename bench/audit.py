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

import chess.pgn
import requests
from openbench_local import SERVER, URL
from run import RUNS, STRUCTURAL_MODELS


def check(condition, message):
    if not condition:
        raise ValueError(message)


def expected_horizon(board, model):
    """Replicate the UCI selector from legal moves, independently of its output."""
    if model == "fixed6.nnue":
        return 6
    if model not in ("flex.nnue", "flex6.nnue", "large-fish.nnue", "JEPAfish-v1.nnue"):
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
                    if side + "_pred" in manifest["sha256"]:
                        check(len(e["forecast"]) == 4, "Missing forecast")
                        if model in {"arena.nnue", "flex.nnue", "flex6.nnue", "large-fish.nnue", "JEPAfish-v1.nnue", "fixed6.nnue"}:
                            check(e.get("horizon") == expected_horizon(board, model),
                                  f"Unexpected forecast horizon in game {i}, ply {ply}")
                    if "blendCp" in e:
                        neural, handcrafted, total = e["blendCp"]
                        check(int((neural + handcrafted) / 2) == total,
                              f"Unexpected current score in game {i}, ply {ply}")
                    reports += 1
                check(start is not None, f"Missing all reports for game {i}")
                check(not cfg.get("no_adjudication") or h["Termination"] != "adjudicated",
                      f"Unexpected score adjudication in game {i}")
                final = game.end().board()
                if h["Termination"] == "ply limit":
                    check(len(moves) >= cfg["max_plies"] and h["Result"] == "1/2-1/2",
                          f"Invalid ply-limit draw in game {i}")
                elif h["Termination"] != "adjudicated":
                    outcome = final.outcome(claim_draw=True)
                    check(outcome and outcome.result() == h["Result"],
                          f"Invalid terminal result in game {i}")
                key = (i - 1) // 2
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

