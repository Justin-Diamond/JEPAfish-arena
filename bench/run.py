"""Play balanced, paired UCI matches through a local OpenBench server."""
from __future__ import annotations

import argparse
import datetime
import json
import multiprocessing
import os
import random
import re
import threading
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, contextmanager, nullcontext
from multiprocessing.util import Finalize
from pathlib import Path

import chess
import chess.engine
from openbench_local import ROOT, LocalTest, digest

RUNS = ROOT / "runs"
STRUCTURAL_MODELS = {"structural.nnue", "structural-only.nnue", "structural-jepa.nnue"}


@contextmanager
def live_feed():
    """Only one producer may publish feed.json. The OS releases locks on exit."""
    RUNS.mkdir(parents=True, exist_ok=True)
    pid = RUNS / "feed.pid"
    with (RUNS / "feed.lock").open("a+b") as handle:
        try:
            if not handle.tell():
                handle.write(b"1")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("An Arena match is already running. Use --no-feed for a background match.") from exc
        snapshot(pid, os.getpid())
        try:
            yield
        finally:
            pid.unlink(missing_ok=True)


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "engine/jepa.exe")
    parser.add_argument("--dev-native", type=Path, default=argparse.SUPPRESS,
                        help="Separate dev binary with the same native telemetry and Model/Mode interface")
    for side in ("dev", "base"):
        parser.add_argument(f"--{side}-model", type=Path)
        parser.add_argument(f"--{side}-mode")
        parser.add_argument(f"--{side}-label")
        parser.add_argument(f"--{side}-engine", type=Path, help="External UCI engine for this side")
        parser.add_argument(f"--{side}-option", action="append", default=[], metavar="NAME=VALUE",
                            help="External UCI option, repeatable. Threads and Hash are controlled by the worker.")
    tc = parser.add_mutually_exclusive_group()
    tc.add_argument("--nodes", type=int)
    tc.add_argument("--depth", type=int, help="Fixed search depth in plies")
    parser.add_argument("--base-depth", type=int, help="Override the base JEPA player's depth with --depth")
    tc.add_argument("--movetime", type=int, help="Fixed milliseconds per move")
    tc.add_argument("--clock", help="Fischer clock in seconds per player, e.g. 60+0.6")
    parser.add_argument("--book", type=Path, default=ROOT / "bench/openings.txt")
    parser.add_argument("--games", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--hash", type=int, default=16)
    parser.add_argument("--jobs", type=int, default=1, help="Parallel pairs, requires --no-feed")
    parser.add_argument("--max-plies", type=int, default=240)
    parser.add_argument("--no-adjudication", action="store_true",
                        help="Disable score-based resignation. Draw rules and ply cap still apply.")
    parser.add_argument("--no-feed", action="store_true", help="Archive only, leave live feed alone")
    args = parser.parse_args(argv)
    if hasattr(args,"dev_native") and args.dev_engine:
        parser.error("--dev-native requires a native dev player")
    for side, default_model, default_label in (("dev","jepa","JEPA NNUE"),("base","baseline","Baseline NNUE")):
        ext = getattr(args, side+"_engine")
        model, mode = getattr(args, side+"_model"), getattr(args, side+"_mode")
        if ext:
            if model or mode:
                parser.error(f"Use --{side}-engine without --{side}-model and --{side}-mode")
            default_label, mode = ext.stem, "external"
        else:
            if getattr(args, side+"_option"):
                parser.error(f"--{side}-option requires --{side}-engine")
            model = model or ROOT / f"models/{default_model}.nnue"
            mode = mode or "plain"
        setattr(args, side+"_model", model)
        setattr(args, side+"_mode", mode)
        setattr(args, side+"_label", getattr(args, side+"_label") or default_label)
    if args.dev_engine and args.base_engine:
        args.engine = None
    if not 1 <= args.jobs <= 32 or (args.jobs > 1 and not args.no_feed):
        parser.error("Use 1-32 jobs. For multiple jobs, pass --no-feed")
    if args.games < 2 or args.games % 2:
        parser.error("Game count must be positive and even")
    if args.depth is not None and not 1 <= args.depth <= 64:
        parser.error("Use a depth of 1-64 plies")
    if args.base_depth is not None and (not args.depth or args.dev_engine or args.base_engine or not 1 <= args.base_depth <= 64):
        parser.error("Use --base-depth 1-64 with --depth and two JEPA players")
    if args.clock is not None:
        if not re.fullmatch(r"\d+(?:\.\d{1,3})?\+\d+(?:\.\d{1,3})?", args.clock):
            parser.error("Expected seconds+increment with millisecond precision")
        args.initial_ns, args.inc_ns = [round(float(x) * 1000) * 1_000_000 for x in args.clock.split("+")]
        if not args.initial_ns:
            parser.error("Expected a positive starting clock")
    elif args.nodes is None and args.depth is None and args.movetime is None:
        args.nodes = 8000
    if any(n is not None and n <= 0 for n in (args.nodes, args.movetime)):
        parser.error("Expected a positive search budget")
    if args.dev_label == args.base_label or not all(
        re.fullmatch(r"[A-Za-z0-9 _.:+()/-]{1,80}", label)
        for label in [args.dev_label, args.base_label]
    ):
        parser.error("Use distinct, plain-text model labels")
    args.tc = args.clock or (f"D={args.depth}" if args.depth else f"MT={args.movetime}" if args.movetime else f"N={args.nodes}")
    if not args.clock:
        del args.clock  # Keep historical manifest schemas unchanged.
    args.base_tc = f"D={args.base_depth}" if args.base_depth else args.tc
    return args


def search_limit(args, side="dev"):
    if args.depth:
        return chess.engine.Limit(depth=(args.base_depth or args.depth) if side == "base" else args.depth)
    if args.movetime:
        return chess.engine.Limit(time=args.movetime / 1000)
    return chess.engine.Limit(nodes=args.nodes)


def clock_limit(clocks, inc_ns):
    return chess.engine.Limit(white_clock=clocks[0] / 1e9, black_clock=clocks[1] / 1e9,
                              white_inc=inc_ns / 1e9, black_inc=inc_ns / 1e9)


def flag_result(board):
    if board.has_insufficient_material(not board.turn):
        return "1/2-1/2"
    return "0-1" if board.turn else "1-0"


def schedule(args):
    openings = []
    positions = set()
    for line in args.book.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        title, text = line.strip().split("|", 1)
        board = chess.Board()
        for san in text.split():
            board.push_san(san)
        key = tuple(board.fen().split()[:4])
        if board.is_game_over() or key in positions or board.ply() >= args.max_plies:
            raise ValueError(f"Duplicate, finished or overlong opening: {line}")
        positions.add(key)
        openings.append((title.strip(), board))
    # Reusing openings with deterministic players would simply replay the same games.
    if args.games > 2 * len(openings):
        raise ValueError("Supply a larger opening book instead of repeating deterministic games")
    random.Random(args.seed).shuffle(openings)
    return openings[:args.games // 2]


def snapshot(path, payload):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False), encoding="utf8")
    # Readers and sync tools can hold the previous version briefly on Windows.
    # Keep the old file readable until an atomic replacement succeeds.
    for attempt in range(21):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt == 20:
                raise
            time.sleep(min(.02 * 2**attempt, .5))


def report(board, move, info, external=False, classical=False):
    if not move or move not in board.legal_moves:
        raise RuntimeError(f"Illegal UCI move {move} at {board.fen()}")
    if external:
        result = {"mode": "external"}
        # Keep the external protocol designation for auditing. This local UCI
        # player has a real rule score and search counters, no concept layer.
        if classical:
            line = info.get("string", "")
            telemetry = json.loads(line[5:]) if line.startswith("jepa ") else {}
            if telemetry.get("mode") != "classical" or type(telemetry.get("rulesCp")) is not int:
                raise RuntimeError("Missing classical score")
            for key in ("rulesCp", "windowCp", "attempts", "retries", "failLow", "failHigh", "tt"):
                if key in telemetry:
                    result[key] = telemetry[key]
    else:
        if not info.get("string", "").startswith("jepa "):
            raise RuntimeError(f"Missing JEPA telemetry: {info.get('string')}")
        result = json.loads(info["string"][5:])
        if len(result.get("current", [])) != 4:
            raise RuntimeError("Missing required position concepts")
        if not {"depth", "nodes", "nps"} <= info.keys():
            raise RuntimeError("Missing JEPA search statistics")
    if "correctionCp" in result:
        base, delta, rules, total = (result.get(k) for k in ("baseCp","correctionCp","rulesCp","staticCp"))
        if (not all(type(v) is int for v in (base, delta, rules, total)) or abs(delta) > 100
                or int((base + delta + rules) / 2) != total):
            raise RuntimeError("Inconsistent boosted evaluation")
    elif "breakdown" in result or "staticCp" in result:
        parts = result.get("breakdown")
        if (
            not isinstance(parts, list)
            or len(parts) != 5
            or any(type(n) is not int for n in parts)
            or type(result.get("staticCp")) is not int
            or sum(parts) != result["staticCp"]
        ):
            raise RuntimeError("Inconsistent additive evaluation")
    result["ply"] = board.ply()
    if info.get("pv") or not external:
        result["pv"] = board.variation_san(info.get("pv", [move]))
    if "time" in info or not external:
        result["timeMs"] = round(info.get("time", 0) * 1000)
    for key in ("depth", "nodes", "nps", "seldepth", "hashfull", "tbhits"):
        if key in info:
            result[key] = info[key]
    if "score" in info:
        score = info["score"].white()
        if score.is_mate():
            result["mate"] = score.mate()
        else:
            result["eval"] = score.score() / 100
    return result


def termination(board, scores, cap):
    outcome = board.outcome()
    if outcome:
        return outcome.result(), outcome.termination.name.lower().replace("_", " ")
    if board.is_repetition(3) or board.is_fifty_moves():
        return "1/2-1/2", "repetition" if board.is_repetition(3) else "fifty moves"
    if len(scores) >= 8 and None not in scores[-8:]:
        if min(scores[-8:]) >= 9:
            return "1-0", "adjudicated"
        if max(scores[-8:]) <= -9:
            return "0-1", "adjudicated"
    if board.ply() >= cap:
        return "1/2-1/2", "ply limit"
    return "*", "in progress"


def play(args, engines, test_id, number, opening, stats, heartbeat=None):
    title, start = opening
    board = start.copy()
    dev_color = (number - 1) % 2  # 0 = White
    names = [args.dev_label, args.base_label][::1 if not dev_color else -1]
    headers = {
        "Event": f"OpenBench {test_id}", "Site": "Local", "Date": datetime.date.today().strftime("%Y.%m.%d"),
        "Round": str(number), "White": names[0], "Black": names[1], "Result": "*",
        "Opening": title, "SearchLimit": args.tc, "Termination": "in progress",
    }
    if args.base_tc != args.tc:
        headers["WhiteLimit"], headers["BlackLimit"] = [args.tc, args.base_tc][::1 if not dev_color else -1]
    moves = [chess.Board().variation_san(start.move_stack)]
    frames = [{"engines": [{}, {}]} for _ in range(board.ply() + 1)]
    scores = []
    last_publish = 0
    last_heartbeat = time.monotonic()
    timed = bool(getattr(args, "clock", None))
    if timed:
        headers["TimeControl"] = args.tc
        clocks = [args.initial_ns] * 2
    else:
        limits = {s: search_limit(args, s) for s in ("dev", "base")}

    def publish(done):
        pgn = "\n".join(f'[{k} "{v}"]' for k, v in headers.items())
        pgn += "\n\n" + " ".join(moves) + " " + headers["Result"]
        data = {"pgn": pgn, "testId": test_id, "gameNumber": number, "frames": frames}
        if done:
            snapshot(RUNS / "replays" / f"{test_id}-{number}.json", data)
        if not args.no_feed:
            snapshot(ROOT / "feed.json", data)
        return pgn

    while headers["Result"] == "*":
        if heartbeat and time.monotonic() - last_heartbeat >= 20:
            if heartbeat("clientHeartbeat").get("stop"):
                raise InterruptedError("Stopped by OpenBench")
            last_heartbeat = time.monotonic()
        color = int(board.turn == chess.BLACK)
        side = "dev" if color == dev_color else "base"
        limit = clock_limit(clocks, args.inc_ns) if timed else limits[side]
        if timed:
            # SimpleEngine disables its transport timeout for a game clock.
            # A wedged process should interrupt the batch for recovery, never hang the pool.
            watchdog = threading.Timer(clocks[color] / 1e9 + 15, engines[side].close)
            watchdog.daemon = True
            watchdog.start()
        try:
            started_ns = time.perf_counter_ns()
            response = engines[side].play(board, limit, game=(test_id, number), info=chess.engine.INFO_ALL)
            elapsed_ns = time.perf_counter_ns() - started_ns
        finally:
            if timed:
                watchdog.cancel()
        if timed:
            clocks[color] -= elapsed_ns
            if clocks[color] <= -getattr(args, "time_margin_ns", 0):
                # A tournament grace margin only moves the flag threshold.
                # Actual time, including any overrun, is still debited in full.
                headers.update(Result=flag_result(board), Termination="time forfeit")
                stats[side + "_flags"] += 1
                frames[-1]["flag"] = {"side": side, "wallNs": elapsed_ns, "overNs": -clocks[color]}
                pgn = publish(True)
                break
            clocks[color] += args.inc_ns
        stats[side + "_wall_ns"] += elapsed_ns
        external_path = getattr(args, side + "_engine", None)
        entry = report(board, response.move, response.info, external_path is not None,
                       classical=bool(external_path and Path(external_path).name == "classical384.exe"))
        if timed:
            entry.update(wallNs=elapsed_ns, clockNs=clocks[color])
            stats[side + "_moves"] += 1
            if "depth" in entry:
                stats[side + "_depth_sum"] += entry["depth"]
                stats[side + "_depth_count"] += 1
        if args.depth:
            entry["limit"] = args.tc if side == "dev" else args.base_tc
        # Attach the observation to the position actually searched; carry only the
        # opponent's previous reading forward with its original ply timestamp.
        frames[-1]["engines"][color] = entry
        stats[side + "_nodes"] += entry.get("nodes", 0)
        stats[side + "_uci_ms"] += entry.get("timeMs", 0)
        if "nodes" not in entry:
            stats[side + "_missing_nodes"] = stats.get(side + "_missing_nodes", 0) + 1
        sign = -1 if color else 1
        if "mate" in entry:
            scores.append(320 if entry["mate"] > 0 else -320)
            stm = f"M{entry['mate'] * sign}"
        elif "eval" in entry:
            scores.append(entry["eval"])
            stm = f"{entry['eval'] * sign:+.2f}"
        else:
            scores.append(None)
            stm = "unknown"
        prefix = "" if color else str(board.fullmove_number) + ". "
        comment = f"{stm}/{entry.get('depth', '?')}"
        if "timeMs" in entry:
            comment += f" {entry['timeMs']/1000:.3f}s"
        if "nodes" in entry:
            comment += f", n={entry['nodes']}"
        if "seldepth" in entry:
            comment += f", sd={entry['seldepth']}"
        if timed:
            mins, seconds = divmod(clocks[color] // 1_000_000, 60000)
            comment += f" [%clk {mins//60}:{mins%60:02}:{seconds//1000:02}.{seconds%1000:03}]"
        moves.append(prefix + board.san(response.move) + " {" + comment + "}")
        board.push(response.move)
        frames.append({"engines": frames[-1]["engines"].copy()})
        headers["Result"], headers["Termination"] = termination(
            board, [] if args.no_adjudication else scores, args.max_plies
        )
        done = headers["Result"] != "*"
        if done or (not args.no_feed and time.monotonic() - last_publish >= .20):
            pgn = publish(done)
            last_publish = time.monotonic()
    value = {"1-0": 2, "0-1": 0, "1/2-1/2": 1}[headers["Result"]]
    print(f"#{test_id} game {number}: {title} {names[0]} vs {names[1]} "
          f"{headers['Result']} ({headers['Termination']}, {board.ply()} plies)", flush=True)
    return (2 - value if dev_color else value), pgn


def run(args):
    with nullcontext() if args.no_feed else live_feed():
        run_locked(args)


def start_external(args, cleanup, hashes, side="base"):
    """Query the actual UCI engine, validate every option and capture reproducible settings."""
    exe = getattr(args, side + "_engine").resolve(strict=True)
    hashes[side] = digest(exe)
    if exe.with_suffix(".bin").is_file():
        hashes[side + "_bin"] = digest(exe.with_suffix(".bin"))
    uci = chess.engine.SimpleEngine.popen_uci(str(exe), cwd=str(exe.parent), timeout=30)
    cleanup.callback(uci.close)
    available = uci.options
    config = {}
    for key, value in (("Threads", 1), ("Hash", args.hash)):
        if key in available:
            config[key] = value
    for option in getattr(args, side + "_option"):
        key, sep, raw = option.partition("=")
        key = key.strip()
        if not sep or key not in available:
            raise ValueError(f"Expected an available UCI option NAME=VALUE, got {option!r}")
        spec = available[key]
        if spec.name.lower() in ("hash", "threads") or spec.name in config or spec.is_managed():
            raise ValueError(f"Duplicate or worker-managed option {key}")
        if spec.type == "button":
            raise ValueError(f"Expected a UCI setting, got a button: {key}")
        if spec.type == "check":
            if raw.lower() not in ("true", "false"):
                raise ValueError(f"Expected true or false for {key}")
            raw = raw.lower() == "true"
        config[spec.name] = spec.parse(raw)
    for setting in ("OwnBook", "Position learning"):
        if setting in available:
            config.setdefault(available[setting].name, False)
    uci.configure(config)
    uci.ping()
    setattr(args, side + "_config", config)
    setattr(args, side + "_uci", uci.id)
    # Some UCI engines load an adjacent/default net. Embedded weights are
    # already covered by the executable hash.
    for key, spec in available.items():
        if (key.lower().startswith("evalfile") or key.lower() in {"nnue file", "weightsfile", "nnuenetpath", "model"}) and (file := config.get(key, spec.default)):
            path = exe.parent / str(file)
            if path.is_file():
                hashes[side + "_" + key] = digest(path)
                if key.lower() == "model":
                    for suffix in ("policy", "pred", "boost", "add"):
                        adjacent = Path(str(path) + "." + suffix)
                        if adjacent.is_file():
                            hashes[side + "_" + key + "_" + suffix] = digest(adjacent)
    probe = (chess.engine.Limit(time=.1) if getattr(args, "clock", None) else
             search_limit(args) if args.movetime else chess.engine.Limit(depth=2) if args.depth else chess.engine.Limit(nodes=1000))
    board = chess.Board()
    sample = uci.play(board, probe, info=chess.engine.INFO_ALL)
    report(board, sample.move, sample.info, external=True)
    return uci


def start_players(args, cleanup):
    engines = {}
    hashes = {"book": digest(args.book)}
    if args.engine:
        hashes["engine"] = digest(args.engine)
    for side in ("dev", "base"):
        if getattr(args, side + "_engine", None):
            engines[side] = start_external(args, cleanup, hashes, side)
            continue
        model = getattr(args, side + "_model").resolve(strict=True)
        hashes[side] = digest(model)
        booster = Path(str(model) + ".boost")
        if booster.exists():
            hashes[side + "_boost"] = digest(booster)
        policy = Path(str(model) + ".policy")
        if policy.exists():
            hashes[side + "_policy"] = digest(policy)
        additive = Path(str(model) + ".add")
        if additive.exists() and model.name == "structural-jepa.nnue":
            raise ValueError("Unexpected additive sidecar on end-to-end model")
        if additive.exists():
            hashes[side + "_add"] = digest(additive)
        pred = Path(str(model) + ".pred")
        if pred.exists():
            hashes[side + "_pred"] = digest(pred)
        binary = getattr(args,"dev_native",args.engine) if side=="dev" else args.engine
        if side=="dev" and hasattr(args,"dev_native"):
            hashes["dev_native"] = digest(binary)
        uci = chess.engine.SimpleEngine.popen_uci(str(binary.resolve(strict=True)))
        cleanup.callback(uci.close)
        config = {"Model": str(model), "Mode": getattr(args, side + "_mode")}
        if "Hash" in uci.options:
            config["Hash"] = args.hash
        if "Threads" in uci.options:
            config["Threads"] = 1
        uci.configure(config)
        uci.ping()
        sample = uci.play(chess.Board(), chess.engine.Limit(nodes=1000), info=chess.engine.INFO_ALL)
        first = report(chess.Board(), sample.move, sample.info)
        if model.name in STRUCTURAL_MODELS and first.get("conceptSet") != "structural":
            raise RuntimeError("Structural model requires an engine with concept set support")
        if additive.exists() and config["Mode"] == "plain" and "breakdown" not in first:
            raise RuntimeError("Additive model requires an engine with score breakdown support")
        if first.get("mode") != config["Mode"]:
            raise RuntimeError(f"Engine did not select requested mode: {config['Mode']}")
        if config["Mode"] == "latent" and "forecast" not in first:
            raise RuntimeError("Latent JEPA requires a predictor sidecar")
        engines[side] = uci
    return engines, hashes


def pair(args, engines, test_id, index, opening, heartbeat=None):
    stats = {"dev_wall_ns": 0, "dev_uci_ms": 0, "dev_nodes": 0,
                 "base_wall_ns": 0, "base_uci_ms": 0, "base_nodes": 0}
    if getattr(args, "clock", None):
        stats.update({s + "_" + key: 0 for s in ("dev", "base")
                      for key in ("moves", "depth_sum", "depth_count", "flags")})
    games = [play(args, engines, test_id, n, opening, stats, heartbeat)
             for n in [index * 2 + 1, index * 2 + 2]]
    scores, pgns = zip(*games)
    # UCI "time" rounds down to milliseconds. Sub-ms searches otherwise produce
    # a zero denominator. Use accumulated UCI round-trip wall time for throughput.
    for side in ("dev", "base"):
        stats[side + "_time"] = max(1, round(stats[side + "_wall_ns"] / 1_000_000))
    return scores, pgns, stats


def worker_init(args, expected, directory):
    # Each subprocess reuses its own two engines, with ucinewgame between starts.
    global players, RUNS
    RUNS = directory
    cleanup = ExitStack()
    Finalize(None, cleanup.close, exitpriority=10)
    players, hashes = start_players(args, cleanup)
    if hashes != expected:
        raise RuntimeError("Engine, model or book changed while starting workers")


def worker_pair(args, test_id, index, opening):
    return pair(args, players, test_id, index, opening)


def pairs(args, engines, openings, server, hashes):
    if args.jobs == 1:
        for i, opening in enumerate(openings):
            if server.post("clientHeartbeat").get("stop"):
                break
            yield pair(args, engines, server.id, i, opening, server.post)
        return

    # Keep at most two pairs per worker queued. Consume in book order; only
    # the coordinator talks to OpenBench, never the isolated engine processes.
    with ProcessPoolExecutor(
        max_workers=args.jobs, mp_context=multiprocessing.get_context("spawn"),
        initializer=worker_init, initargs=(args, hashes, RUNS),
    ) as pool:
        queue = deque()
        cursor = 0
        for _ in openings:
            if server.post("clientHeartbeat").get("stop"):
                break
            while cursor < len(openings) and len(queue) < args.jobs * 2:
                queue.append(pool.submit(worker_pair, args, server.id, cursor, openings[cursor]))
                cursor += 1
            pending = queue.popleft()
            while True:
                try:
                    result = pending.result(timeout=20)
                    break
                except TimeoutError:
                    if pending.done():
                        result = pending.result()
                        break
                    if server.post("clientHeartbeat").get("stop"):
                        raise InterruptedError("Stopped by OpenBench")
            yield result


def run_locked(args):
    openings = schedule(args)
    (RUNS / "replays").mkdir(parents=True, exist_ok=True)
    with ExitStack() as cleanup:
        engines, hashes = start_players(args, cleanup)
        if args.jobs > 1:
            cleanup.close()  # Preflight succeeded. Workers launch private copies.
        server = LocalTest(args)
        out = RUNS / f"match-{server.id}.json"
        failed = True
        manifest = {"config": {k: v.name if isinstance(v, Path) else v for k,v in vars(args).items()},
                    "sha256": hashes, "openings": [name for name,_ in openings], "pairs": []}
        try:
            snapshot(out, manifest)
            for index, (scores, pgns, stats) in enumerate(pairs(args, engines, openings, server, hashes)):
                server.submit(index * 2 + 2, scores, pgns, stats)
                manifest["pairs"].append({"opening": openings[index][0],
                                          "dev_points": [v/2 for v in scores], **stats})
                snapshot(out, manifest)
            failed = False
        except InterruptedError as error:
            print(str(error), flush=True)
            failed = False
        finally:
            manifest["results"] = server.close(failed)
            snapshot(out, manifest)


if __name__ == "__main__":
    run(options())

