"""Independently recover Arena Elo from the public match records, using only Python 3."""
import csv
import json
import math
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"


def solve(opponents, target):
    """Player Elo whose sum of expected scores matches an observed score."""
    low, high = -10000, 10000
    for _ in range(46):
        middle = (low + high) / 2
        predicted = sum(1 / (1 + 10 ** ((other - middle) / 400)) for other in opponents)
        if predicted < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def ratings(event):
    anchor, = {m["dev"] for m in event["calibrations"]}
    levels = event["methods"]["levels"]
    assert sorted(levels.values()) == [1900, 2200, 2500, 2800]
    assert len(event["calibrations"]) == len(levels)
    assert all(m["games"] == 100 for m in event["calibrations"])
    anchor_elo = solve([levels[m["base"]] for m in event["calibrations"]],
                       sum(m["w"] + .5*m["d"] for m in event["calibrations"]) / 100)
    players = {row["name"]: row for row in event["rows"]}
    assert "Stockfish 16" not in players
    pairings = set(map(frozenset, combinations(players, 2)))
    totals = {name: [0, 0, 0] for name in players}
    for m in event["matches"]:
        a, b = m["dev"], m["base"]
        pairings.remove(frozenset((a, b)))
        assert m["games"] == m["w"] + m["d"] + m["l"] == 100
        for name, result in ((a, "wdl"), (b, "ldw")):
            for i, col in enumerate(result):
                totals[name][i] += m[col]
    assert not pairings
    # One virtual draw per player, divided evenly over all opponents.
    games = 100 * (len(players)-1)
    weight = 100 + 1 / (len(players)-1)
    target = {}
    for name, (wins, draws, losses) in totals.items():
        r = players[name]
        assert [wins, draws, losses] == [r["w"], r["d"], r["l"]]
        assert r["games"] == games
        target[name] = (wins + .5 * (draws+1)) / weight
    # Successive single-player fits are independent of the tournament's
    # simultaneous matrix solver. Recenter on the same player at each pass.
    values = dict.fromkeys(players, anchor_elo)
    for _ in range(2000):
        new = {a: solve([values[b] for b in players if b != a], target[a]) for a in players}
        offset = anchor_elo - new[anchor]
        error = max(abs(new[a]+offset-values[a]) for a in players)
        values = {a: new[a]+offset for a in players}
        if error < 1e-6:
            break
    else:
        raise ArithmeticError("The independent rating fit failed to converge.")
    for a, score in values.items():
        assert math.isfinite(score) and round(score) == players[a]["elo"], (a, score, players[a]["elo"])
    return players


def verify():
    data = json.loads((PUBLIC/"arena384/field.json").read_bytes())
    rows = ratings(data)
    assert data["dashboardComplete"] and len(rows) == 27
    assert len({m["id"] for m in data["matches"]}) == 351
    limited = "Stockfish 19 (2400)"
    assert {limited, "Stockfish 19"} <= rows.keys()
    assert limited not in data["methods"]["levels"]
    match = next(m for m in data["matches"] if m["id"] == 840)
    assert (match["dev"],match["base"],match["w"],match["d"],match["l"]) == (
        "Super JEPAfish", limited, 59, 17, 24)
    for filename, key, prefix in [("field", "engine_id", ""), ("opponents", "opponent_engine_id", "opponent_")]:
        with (PUBLIC/"study-data"/(filename+".csv")).open(encoding="utf-8-sig", newline="") as src:
            records = list(csv.DictReader(src))
        expected = set(rows) - ({"Super JEPAfish"} if prefix else set())
        assert {e[key] for e in records} == expected and len(records) == len(expected)
        for record in records:
            row = rows[record[key]]
            for label, field in [("rank","rank"), ("elo","elo"), ("elo_lo95","eloLo"), ("elo_hi95","eloHi")]:
                assert int(record[prefix+label]) == row[field]
    print("Verified all 351 matches, 27 local ratings and both CSV tables.")
    for name, row in rows.items():
        print(row["rank"], name, row["elo"], row["eloLo"], row["eloHi"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for verification.")
    verify()
