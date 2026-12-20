"""Cold, equal-node move choices with the JEPA, direct, and no-policy controls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
from queue import SimpleQueue
from time import monotonic

import chess
import chess.engine

from acpl import CAP, OPTIONS, ROOT, STOCKFISH, evaluate, hash_file
from influence import NODES, query
from move_quality import BUDGET, MARGIN, save, summary
from speed import start

SOURCE = ROOT / "bench/move_quality.json"
OUTPUT = ROOT / "runs/policy/quality.json"
ENGINE = ROOT / "engine/jepa-policy.exe"
MODEL = ROOT / "models/JEPA-policy.nnue"
SIDECAR = Path(str(MODEL) + ".policy")
MODES = ("tuned", "directpolicy", "policy")
COUNT = 500


def run():
    assert NODES == 8000 and BUDGET == 60000
    assert MODEL.read_bytes() == MODEL.with_name("JEPAfish-v1.nnue").read_bytes()
    source = json.loads(SOURCE.read_bytes())["boards"][:COUNT]
    positions = [{k: row[k] for k in ("source", "ply", "fen")} for row in source]
    assert len(positions) == COUNT == len({r["fen"] for r in positions})
    files = (SOURCE, ENGINE, MODEL, SIDECAR, STOCKFISH, Path(__file__),
             ROOT / "bench/move_quality.py", ROOT / "bench/influence.py", ROOT / "bench/acpl.py")
    hashes = {p.name: hash_file(p) for p in files}
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    ready = SimpleQueue()
    rows = []
    start_time = monotonic()
    with ExitStack() as stack:
        # Two job slots. Only one single-threaded engine runs in each at a time.
        for _ in range(2):
            players = [start(stack, ENGINE, MODEL, mode, 16) for mode in MODES]
            judge = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
                str(STOCKFISH), cwd=str(STOCKFISH.parent), timeout=60))
            assert judge.id["name"] == "Stockfish 19"
            judge.configure(OPTIONS)
            ready.put((players, judge))

        def assess(position):
            board = chess.Board(position["fen"])
            players, judge = ready.get()
            try:
                choices = [query(proc, board, mode, False) for proc, mode in zip(players, MODES)]
                moves = [c["move"] for c in choices]
                row = dict(**position, moves=moves, depths=[c["depth"] for c in choices],
                           nodes=[c["nodes"] for c in choices])
                if len(set(moves)) > 1:
                    row["judge"] = {m: evaluate(judge, board, BUDGET, chess.Move.from_uci(m))
                                    for m in sorted(set(moves))}
                return row
            finally:
                ready.put((players, judge))

        with ThreadPoolExecutor(max_workers=2) as pool:
            for row in pool.map(assess, positions):
                rows.append(row)
                if len(rows) % 50 == 0:
                    print(len(rows), "/", COUNT, "in", round(monotonic() - start_time, 1), "s",
                          sum(len(r.get("judge", {})) for r in rows), "judge searches", flush=True)
    # The shared summary bootstraps complete source games and counts identical
    # choices as zero. Relabel each pair to match this experiment's modes.
    stats = [dict(summary(rows, i, j), earlier=MODES[i], later=MODES[j])
             for i, j in ((0, 2), (1, 2), (0, 1))]
    assert hashes == {p.name: hash_file(p) for p in files}
    result = dict(players=MODES, sha256=hashes, positions=len(rows), source_games=len({r["source"] for r in rows}),
                  sample="bench/move_quality.json boards[0:500]", player_nodes=NODES, judge="Stockfish 19",
                  judge_options=OPTIONS, judge_nodes=BUDGET, judge_searches=sum(len(r.get("judge", {})) for r in rows),
                  threshold=MARGIN, cap=CAP, bootstrap=dict(unit="source game", seed=1303, draws=5000, level=.95),
                  positive_favors="later", summary=stats, boards=rows)
    save(OUTPUT, result)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    run()
