"""Compare release decisions to identity forecasts on the same node budgets."""

import json
import shutil
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from pathlib import Path
from influence import positions, query, HASH, NODES, SEARCH_FIELDS
from speed import ROOT, start


def run():
    base = ROOT / "release/JEPAfish-v1"
    exe = base / "JEPAfish-v1.exe"
    model = base / "JEPAfish-v1.nnue"
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        copy = Path(tmp) / model.name
        shutil.copyfile(model, copy)
        Path(str(copy) + ".pred").write_bytes(bytes(3 * 66112 * 4))
        players = [
            start(stack, exe, net, mode, HASH)
            for net, mode in (
                (model, "foresight"),
                (copy, "foresight"),
                (model, "tuned"),
            )
        ]
        rows = []
        for label, board in positions():
            actual, identity, tuned = [
                query(player, board, mode, i == 1)
                for i, (player, mode) in enumerate(
                    zip(players, ("foresight", "foresight", "tuned"))
                )
            ]
            assert all(identity[f] == tuned[f] for f in SEARCH_FIELDS), label
            rows.append(
                dict(opening=label, fen=board.fen(), release=actual, identity=identity)
            )
        summary = {
            key: sum(r["release"][key] != r["identity"][key] for r in rows)
            for key in SEARCH_FIELDS
        }
        print(len(rows), summary)
        (ROOT / "bench/v1_control.json").write_text(
            json.dumps(
                dict(nodes=NODES, changes=summary, positions=rows),
                separators=(",", ":"),
            )
            + "\n",
            encoding="utf8",
        )


if __name__ == "__main__":
    run()
