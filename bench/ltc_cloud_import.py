"""Import complete 50-opening cloud matches into the local long-clock OpenBench arena."""
import argparse
import io
import json
import logging
import os
import re
import sqlite3
from collections import Counter
from contextlib import ExitStack, closing
from datetime import datetime
from pathlib import Path

import arena_ltc as arena
import chess.pgn
from arena_ltc_worker import BOOK, OUT, PAIRS, ROOT, TC, options, run, verify_core, FULL
from audit import audit_clock, check
from openbench_local import SERVER, LocalTest

logger = logging.getLogger(__name__)


def check_report(report, mode, ply):
    check(report["mode"] == mode and report["ply"] == ply, f"Wrong player report at ply {ply}")
    for key in ("nodes", "timeMs", "depth", "clockNs"):
        if key in report:
            check(type(report[key]) is int and report[key] >= 0, f"Invalid {key} at ply {ply}")
    if mode == "external":
        check(not {"current", "forecast", "conceptSet", "breakdown", "staticCp"} & report.keys(),
              "Unexpected external concepts")
        return
    check(len(report["current"]) == 4 and "conceptSet" not in report, "Invalid concepts")
    if "blendCp" in report:
        neural, rules, total = report["blendCp"]
        check(int((neural + rules) / 2) == total, "Inconsistent evaluation")
    if mode == "super":
        drift = report["driftMse"]
        width = 20 if drift <= .0008 else 60 if drift >= .0028 else 40
        check(0 <= drift <= 1 and report["windowCp"] == width and report["predictions"] == 1
              and report["horizon"] == 4 and not report.get("forecastBiasCp")
              and report["failLow"] + report["failHigh"] == report["retries"] <= report["attempts"],
              f"Invalid JEPAfish telemetry at ply {ply}")


def check_game(replay, cloud_id, number, opening, cfg, stats):
    title, start = opening
    sides = ("dev", "base") if number % 2 else ("base", "dev")
    check(type(replay["testId"]) is int and type(replay["gameNumber"]) is int
          and replay["testId"] == cloud_id and replay["gameNumber"] == number, "Wrong replay ID")
    pgn = replay["pgn"]
    game = chess.pgn.read_game(io.StringIO(pgn))
    check(game and not game.errors, f"Bad PGN for game {number}")
    h = game.headers
    datetime.strptime(h["Date"], "%Y.%m.%d")
    headers = {
        "Event": f"OpenBench {cloud_id}", "Site": "Local", "Date": h["Date"], "Round": str(number),
        "White": cfg[sides[0] + "_label"], "Black": cfg[sides[1] + "_label"], "Result": h["Result"],
        "Opening": title, "SearchLimit": TC, "Termination": h["Termination"], "TimeControl": TC,
    }
    tags, body = pgn.split("\n\n", 1)
    check(tags == "\n".join(f'[{k} "{v}"]' for k, v in headers.items()), f"Wrong tags in game {number}")
    moves, frames = list(game.mainline_moves()), replay["frames"]
    check(start.ply() <= len(moves) <= cfg["max_plies"] and len(frames) == len(moves) + 1,
          f"Invalid replay length in game {number}")
    check(moves[:start.ply()] == start.move_stack, f"Unexpected opening in game {number}")
    # The permissive PGN parser can skip malformed tokens, extra games or variations.
    check(re.sub(r" \{[^{}\n]*\}", "", body) == chess.Board().variation_san(moves) + " " + h["Result"],
          f"Unexpected movetext in game {number}")
    board = start.copy()
    for ply in range(start.ply(), len(moves)):
        check(run.termination(board, [], cfg["max_plies"])[0] == "*" and moves[ply] in board.legal_moves,
              f"Illegal continuation in game {number}, ply {ply}")
        color = ply % 2
        check_report(frames[ply]["engines"][color], cfg[sides[color] + "_mode"], ply)
        board.push(moves[ply])
    if h["Termination"] != "time forfeit":
        check(run.termination(board, [], cfg["max_plies"]) == (h["Result"], h["Termination"]),
              f"Wrong result in game {number}")
    audit_clock(cfg, game, frames, start.ply(), sides, board, stats)
    value = {"1-0": 2, "1/2-1/2": 1, "0-1": 0}[h["Result"]]
    return value if number % 2 else 2 - value


def check_pair(data, leg, index, opening, cfg, hashes):
    check(type(data["leg"]) is int and type(data["opening"]) is int
          and (data["leg"], data["opening"]) == (leg, index), "Wrong pair index")
    check(data["sha256"] == hashes, "Engine, model or book digest mismatch")
    jobs = data["config"]["jobs"]
    check(type(jobs) is int and 1 <= jobs <= 32 and data["config"] == {**cfg, "jobs": jobs},
          "Cloud settings differ from local fixture")
    check(len(data["games"]) == 2, "Missing color reversal")
    stats = Counter({f"{side}_{key}": 0 for side in ("dev", "base")
                     for key in ("moves", "wall_ns", "uci_ms", "nodes", "flags", "depth_sum", "depth_count")})
    scores = [check_game(game, 1_000_000 + leg, 2 * index + n, opening, cfg, stats)
              for n, game in enumerate(data["games"], 1)]
    for side in ("dev", "base"):
        stats[side + "_time"] = max(1, round(stats[side + "_wall_ns"] / 1_000_000))
    check(data["scores"] == scores and all(type(v) is int for v in data["scores"]), "Wrong pair scores")
    check(data["stats"] == dict(stats) and all(type(v) is int for v in data["stats"].values()),
          "Wrong pair statistics")


def prepare(folder, leg):
    """Validate and retain all 100 replays before creating any OpenBench records."""
    args = options(leg, 1)
    openings = run.schedule(args)
    with ExitStack() as cleanup:
        if FULL:
            # Probe exactly the same CPU policy adapters that played on the VMs.
            from ltc_cloud_play import start_players
            _, hashes = start_players(args, cleanup)
        else:
            _, hashes = run.start_players(args, cleanup)
    cfg = {k: v.name if isinstance(v, Path) else v for k, v in vars(args).items()}
    pairs = []
    for index, opening in enumerate(openings):
        path = folder / f"{leg}-{index}.json"
        try:
            data = json.loads(path.read_bytes())
            json.dumps(data, allow_nan=False)  # snapshot() must be able to serialize every frame.
            check_pair(data, leg, index, opening, cfg, hashes)
        except Exception as exc:
            raise ValueError(f"{path}: {exc}") from exc
        pairs.append(data)
    args.jobs = cfg["jobs"] = max(p["config"]["jobs"] for p in pairs)
    manifest = {"config": cfg, "sha256": hashes, "openings": [name for name, _ in openings],
                "cloud": {"leg": leg, "jobs": [p["config"]["jobs"] for p in pairs]}, "pairs": []}
    return args, manifest, pairs


def existing_test(pair):
    """A crash between LocalTest creation and the first snapshot can leave only a DB row."""
    with closing(sqlite3.connect((SERVER / "db.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT t.id FROM OpenBench_test t JOIN OpenBench_engine d ON t.dev_id=d.id "
            "JOIN OpenBench_engine b ON t.base_id=b.id WHERE d.name=? AND b.name=? "
            "AND t.dev_time_control=? AND t.base_time_control=? AND t.book_name=? AND t.max_games=100",
            (*pair, TC, TC, BOOK.name)
        ).fetchall()
        # Earlier strict-clock tests remain available at their original IDs.
        # Allow exactly those tests to coexist with this independent rerun.
        for (number,) in rows:
            previous = ROOT / "runs/arena-ltc" / f"match-{number}.json"
            if previous.is_file():
                config = json.loads(previous.read_bytes())["config"]
                if (config["dev_label"], config["base_label"]) == pair and not config.get("time_margin_ns"):
                    continue
            return number
        return None


def submit(args, manifest, pairs):
    pair = args.dev_label, args.base_label
    arena.service()
    check(pair not in arena.matches() and not existing_test(pair), f"Already started {pair}")
    (OUT / "replays").mkdir(exist_ok=True)
    server = LocalTest(args)
    path = OUT / f"match-{server.id}.json"
    failed = True
    try:
        run.snapshot(path, manifest)
        for index, data in enumerate(pairs):
            pgns = []
            for replay in data["games"]:
                # Only the validated leading Event tag and testId carry the worker's temporary ID.
                pgn = f'[Event "OpenBench {server.id}"]\n' + replay["pgn"].split("\n", 1)[1]
                local = {**replay, "testId": server.id, "pgn": pgn}
                run.snapshot(OUT / "replays" / f"{server.id}-{local['gameNumber']}.json", local)
                pgns.append(pgn)
            server.submit(2 * index + 2, data["scores"], pgns, data["stats"])
            manifest["pairs"].append({"opening": manifest["openings"][index],
                                      "dev_points": [v / 2 for v in data["scores"]], **data["stats"]})
            run.snapshot(path, manifest)
        failed = False
    finally:
        manifest["results"] = server.close(failed)
        run.snapshot(path, manifest)


def import_ready(folder, check_only=False):
    verify_core()
    existing = arena.matches()
    files = {path.name for path in folder.glob("*.json")}
    errors = []
    for leg, pair in enumerate(PAIRS):
        try:
            if pair in existing:
                # Recheck an interrupted post-upload audit without submitting any games again.
                trial = existing[pair]
                if check_only or "cloud" not in trial:
                    continue
                result = trial.get("results", {})
                check(result.get("games") == 100 and not result.get("error"), f"Review interrupted leg {leg}")
                if (OUT / "verified" / f"{result['id']}.txt").exists():
                    continue
                arena.service()
            elif all(f"{leg}-{i}.json" in files for i in range(50)):
                arena.log("Checking cloud leg", leg, *pair)
                prepared = prepare(folder, leg)
                if check_only:
                    arena.log("Validated 100 games in leg", leg)
                    continue
                submit(*prepared)
            else:
                continue
            (OUT / "verified").mkdir(exist_ok=True)
            arena.verify(pair)
            arena.refresh()
        except Exception:
            logger.exception("Cloud leg %d failed", leg)
            errors.append(leg)
    if errors:
        raise RuntimeError(f"Cloud legs needing review: {errors}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Directory containing LEG-OPENING.json files")
    parser.add_argument("--check-only", action="store_true", help="Validate new matches without contacting OpenBench")
    args = parser.parse_args()
    folder = args.input.resolve(strict=True)
    os.chdir(ROOT)
    if args.check_only:
        import_ready(folder, True)
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        # Local play may continue on disjoint legs. Serialize competing importers only.
        with (OUT / "cloud-import.lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            import_ready(folder)
