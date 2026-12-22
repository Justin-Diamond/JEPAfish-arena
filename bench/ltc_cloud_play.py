"""Play a VM's assigned long-clock pairs under Wine, without contacting OpenBench."""
import argparse
import json
import multiprocessing
import os
import shutil
import threading
import traceback
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import arena_ltc_worker as arena
import chess.engine
import run


def wine_path():
    candidates = [os.environ["WINE64"]] if "WINE64" in os.environ else [
        "wine64", "/usr/lib/wine/wine64", "wine"
    ]
    for candidate in candidates:
        if path := shutil.which(candidate):
            return str(Path(path).absolute())
    raise FileNotFoundError("Install Wine64 or set WINE64 to the loader's absolute path")


class WineEngine(chess.engine.SimpleEngine):
    """Adapt only the launch command and native model path for run.start_players."""

    @classmethod
    def popen_uci(cls, command, **kwargs):
        # External players resolve their files relative to the executable.
        # Native engines run from the repository and use a relative Model.
        kwargs.setdefault("cwd", str(arena.ROOT))
        kwargs.setdefault("timeout", 30)
        if arena.FULL and Path(command).suffix == ".py":
            # The two CPU policy adapters share code across both operating systems.
            from ltc_rivals_extra import python_command
            python = python_command(command)
            if not python:
                raise ValueError(f"Unknown policy adapter: {command}")
            return super().popen_uci(python, **kwargs)
        launch = [command] if os.name == "nt" else [wine_path(), command]
        return super().popen_uci(launch, **kwargs)

    def configure(self, options):
        if os.name != "nt" and "Model" in options and Path(options["Model"]).is_absolute():
            model = Path(options["Model"]).relative_to(arena.ROOT)
            options = {**options, "Model": model.as_posix()}
        super().configure(options)


def start_players(args, cleanup):
    # Each process starts one pair at a time. Scope the substitution to
    # startup so the original hashes, UCI checks and settings stay intact.
    original = chess.engine.SimpleEngine
    chess.engine.SimpleEngine = WineEngine
    try:
        return run.start_players(args, cleanup)
    finally:
        chess.engine.SimpleEngine = original


def probe():
    # The benchmark plays as an external opponent to JEPAfish, and as a
    # native engine against the rest of the field. Exercise both paths.
    names = arena.NAMES
    failed = []
    for matchup in [names[:2], *zip(names[1::2], names[2::2])]:
        args = arena.options(arena.PAIRS.index(matchup), 1)
        print("Probing", *matchup, flush=True)
        try:
            with ExitStack() as cleanup:
                engines, _ = start_players(args, cleanup)
                for side, player in engines.items():
                    board = chess.Board()
                    limit = run.clock_limit([3_000_000_000] * 2, 30_000_000)
                    timer = threading.Timer(12, player.close)
                    timer.daemon = True
                    timer.start()
                    try:
                        reply = player.play(board, limit, game="probe", info=chess.engine.INFO_ALL)
                    finally:
                        timer.cancel()
                    external = getattr(args, side + "_engine") is not None
                    run.report(board, reply.move, reply.info, external=external)
                    print("OK", getattr(args, side + "_label"), player.id,
                          getattr(args, side + "_config", {}), reply.move, flush=True)
        except Exception:
            traceback.print_exc()
            failed.append(matchup)
    if failed:
        raise SystemExit(f"Failed probes: {failed}")
    print(f"Probed all {len(names)} players", flush=True)


def load_queue(path, opening_count):
    queue = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(queue, list):
        raise ValueError("Expected an ordered list of [leg, opening] indices")
    seen = set()
    for item in queue:
        if (not isinstance(item, list) or len(item) != 2
                or any(type(n) is not int for n in item)
                or not 0 <= item[0] < len(arena.PAIRS) or not 0 <= item[1] < opening_count):
            raise ValueError(f"Invalid pair: {item!r}")
        if arena.FULL and item[0] < arena.extension.OLD_LEGS:
            raise ValueError(f"Already played in the first 7,800 games: {item!r}")
        if tuple(item) in seen:
            raise ValueError(f"Duplicate pair: {item!r}")
        seen.add(tuple(item))
    return queue


def play_pair(args, engines, hashes, leg, index, opening, target):
    test_id = 1_000_000 + leg
    # run.pair writes the original replays here. Publish only complete pairs.
    with TemporaryDirectory() as tmp:
        run.RUNS = Path(tmp)
        replays = run.RUNS / "replays"
        replays.mkdir()
        scores, _, stats = run.pair(args, engines, test_id, index, opening)
        games = [json.loads((replays / f"{test_id}-{number}.json").read_text(encoding="utf8"))
                 for number in (index * 2 + 1, index * 2 + 2)]
    config = {k: v.name if isinstance(v, Path) else v for k, v in vars(args).items()}
    run.snapshot(target, {"leg": leg, "opening": index, "scores": scores, "stats": stats,
                          "games": games, "sha256": hashes, "config": config})


def worker(opts, queue, cursor, openings):
    current = None
    with ExitStack() as cleanup:
        while True:
            with cursor.get_lock():
                if cursor.value == len(queue):
                    return
                leg, index = queue[cursor.value]
                cursor.value += 1
            target = opts.out / f"{leg}-{index}.json"
            if target.is_file():
                continue
            print(f"Slot {opts.slot} PID {os.getpid()} starting {leg}-{index}", flush=True)
            if current != leg:
                cleanup.close()
                args = arena.options(leg, opts.jobs)
                engines, hashes = start_players(args, cleanup)
                current = leg
            play_pair(args, engines, hashes, leg, index, openings[index], target)
            print(f"Slot {opts.slot} finished {leg}-{index}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot", type=int, default=0, help="VM number for logging")
    parser.add_argument("--jobs", type=int, default=8, choices=range(1, 33))
    parser.add_argument("--queue", type=Path, default=Path("queue.json"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--probe", action="store_true", help="Check every player without playing games")
    opts = parser.parse_args()
    os.environ.setdefault("WINEDEBUG", "-all")
    arena.verify_core()
    if opts.probe:
        return probe()
    openings = run.schedule(arena.options(0, 1))
    queue = load_queue(opts.queue, len(openings))
    opts.out.mkdir(parents=True, exist_ok=True)
    ctx = multiprocessing.get_context("spawn")
    cursor = ctx.Value("i", 0)
    children = [ctx.Process(target=worker, args=(opts, queue, cursor, openings))
                for _ in range(min(opts.jobs, len(queue)))]
    for child in children:
        child.start()
    for child in children:
        child.join()
    if any(child.exitcode != 0 for child in children):
        raise SystemExit("At least one worker failed. Review logs and resume with the same queue and output.")
    print(f"Slot {opts.slot} complete ({len(queue)} pairs)", flush=True)


if __name__ == "__main__":
    main()
