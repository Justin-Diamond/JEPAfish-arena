"""Render the field and JEPAfish match tables from a four-arena dashboard.

table_field(data) and table_opponents(data) return HTML tables. In the second
table paired metrics put JEPAfish first. write_csv(data, folder) returns the
paths to field.csv and opponents.csv, retaining the dashboard's precision.
"""
import csv
import json
from html import escape
from pathlib import Path

FISH = "Super JEPAfish"
DISPLAY = {
    "Stockfish 16": "Stockfish 16 (no Elo cap)",
    "Stockfish 19": "Stockfish 19 (no Elo cap)",
    "Stockfish 19 (2400)": "Stockfish 19 (2,400 setting)",
    **json.loads((Path(__file__).resolve().parents[1]/"arena-names.json").read_bytes()),
    "Lc0 0.32.1": "Leela Chess Zero 0.32.1",
    "ChessJEPA Difference": "Antix5 ChessJEPA Difference",
}
DASH = "—"
MEASURES = {
    "ms": "ms_per_move", "depth": "depth", "seldepth": "selective_depth",
    "nodes": "nodes_per_move", "nps": "nps", "moves": "moves", "plies": "plies_per_game",
    "wallNS": "wall_ns", "wall": "wall_seconds", "horizon": "forecast_horizon",
    "forecasts": "forecasts_per_move", "acpl": "acpl", "n": "sampled_decisions",
    "judgedGames": "judged_games", "acplComplete": "acpl_complete", "medianCp": "median_loss_cp",
    "bestPct": "best_move_pct", "ge50Pct": "loss_ge_50_pct", "ge100Pct": "loss_ge_100_pct",
    "ge200Pct": "loss_ge_200_pct",
}


def game_count(name):
    if "JEPAfish" in name or "Benchmark NNUE" in name:
        return "1,000,000"
    if name in ("Weiss 2","Classical Benchmark"): return "N/A"
    if name=="LeWM-Chess": return "10,000 cap"
    if name=="ChessJEPA Difference": return "20,000 pool"
    return "Unknown"

def display(name):
    return DISPLAY.get(name, name)


def ordered(data):
    rows = data["rows"]
    complete = data.get("poolComplete", data.get("final", False)) and all(
        r.get("rank") is not None and r.get("elo") is not None for r in rows)
    counts = data.get("counts", {})
    if "expectedPairings" in counts:
        complete = complete and counts.get("pairings") == counts["expectedPairings"]
    if complete or data.get("provisional"):
        return sorted(rows, key=lambda r:r["rank"] or len(rows)+1)
    # Legacy partial snapshots have no verified live ratings.
    return [dict(r, rank=None, elo=None, eloLo=None, eloHi=None)
            for r in sorted(rows, key=lambda r:display(r["name"]).casefold())]


def opponents(data):
    records = {}
    for leg in data.get("matches", []):
        if FISH not in (leg["dev"], leg["base"]):
            continue
        if leg["base"] == FISH:
            def opposite(field):
                return None if leg.get(field) is None else -leg[field]
            leg = dict(leg, dev=FISH, base=leg["dev"], w=leg["l"], l=leg["w"],
                       scorePct=100-leg["scorePct"], delta=opposite("delta"),
                       lo=opposite("hi"), hi=opposite("lo"),
                       devStats=leg["baseStats"], baseStats=leg["devStats"])
        if leg["base"] in records:
            raise ValueError(f"Duplicate match against {leg['base']}")
        records[leg["base"]] = leg
    for row in ordered(data):
        if row["name"] != FISH:
            yield row, records.get(row["name"])


def number(value, digits=0):
    return DASH if value is None else f"{value:,.{digits}f}"


def interval(value, low, high, signed=False):
    if value is None:
        return DASH
    def point(x):
        if x is None:
            return DASH
        rounded = round(x)
        return (f"{rounded:+d}" if signed and rounded else str(rounded)).replace("-", "−")
    limits = f" [{point(low)}, {point(high)}]" if low is not None or high is not None else ""
    return point(value) + limits


def record(row):
    if not row or not row.get("games"):
        return "Pending", DASH
    return f"{row['w']}/{row['d']}/{row['l']}", number(row["scorePct"], 1)


def acpl(row):
    if row.get("acpl") is None:
        return DASH
    title = f"{number(row.get('n'))} sampled decisions in {number(row.get('judgedGames'))} games"
    if row.get("acplCI"):
        low, high = row["acplCI"]
        title += f" · 95% interval [{number(low, 2)}, {number(high, 2)}]"
    return f"<span title='{title}'>{number(row['acpl'], 2)}</span>"


def table(label, headings, rows):
    parts = [f"<table aria-label='{escape(label)}'><thead><tr>"]
    parts.extend(f"<th scope='col'>{h}</th>" for h in headings)
    parts.append("</tr></thead><tbody>")
    for featured, cells in rows:
        parts.append("<tr class='featured'>" if featured else "<tr>")
        parts.extend(f"<td>{value}</td>" for value in cells)
        parts.append("</tr>")
    return "".join(parts) + "</tbody></table>"


def field_rows(data):
    for r in ordered(data):
        params = "Classical" if r["name"] == "Weiss 2" else number(r.get("parameters"))
        yield r["name"] == FISH, (
            number(r["rank"]), escape(display(r["name"])), interval(r["elo"], r["eloLo"], r["eloHi"]),
            params, game_count(r["name"]), number(r.get("mb"), 2), *record(r),
            number(r.get("ms"), 2), number(r.get("depth"), 2), number(r.get("nodes")),
            number(r.get("nps")), acpl(r),
        )


def table_field(data: dict) -> str:
    """Show every entrant, sorted by the latest available field rank."""
    return table("Round-robin standings",
                 ("Rank", "Engine", "Elo [95% CI]", "Neural params", "Training games", "Size (MB)", "W/D/L", "Score %",
                  "ms/move", "Depth", "Nodes", "NPS", "ACPL"), field_rows(data))


def opponent_rows(data):
    for r, leg in opponents(data):
        name = escape(display(r["name"]))
        if not leg:
            yield False, (number(r["rank"]), name, *record(None), *([DASH]*6))
            continue
        link = f"<a href='?games={int(leg['id'])}' title='Replay match {int(leg['id'])}'>{name}</a>"
        def paired(key, digits):
            return "/".join(number(leg[k].get(key), digits) for k in ("devStats", "baseStats"))
        yield False, (
            number(r["rank"]), link, *record(leg),
            interval(leg.get("delta"), leg.get("lo"), leg.get("hi"), signed=True),
            paired("ms", 1), paired("depth", 2), paired("nodes", 0), paired("nps", 0),
            acpl(leg["devStats"]) + "/" + acpl(leg["baseStats"]),
        )


def table_opponents(data: dict) -> str:
    """Show JEPAfish results, direct OpenBench Elo and paired search statistics."""
    return table("JEPAfish against each opponent. Paired figures show JEPAfish first.",
                 ("Rank", "Opponent", "W/D/L", "Score %", "ΔElo [95% CI]",
                  "ms/move", "Depth", "Nodes", "NPS", "ACPL"), opponent_rows(data))


def identity(r):
    return dict(rank=r.get("rank"), engine=display(r["name"]), engine_id=r["name"],
                origin=r.get("origin"), neural_parameters=r.get("parameters"),training_games=game_count(r["name"]).replace(",",""),
                evaluation="Classical" if r["name"] in ("Weiss 2","Classical Benchmark") else ("Hybrid" if game_count(r["name"])=="1,000,000" else "Neural"),
                deployed_mb=r.get("mb"), weights_mb=r.get("weightMB"), peak_mib=r.get("peakMiB"),
                elo=r.get("elo"), elo_lo95=r.get("eloLo"), elo_hi95=r.get("eloHi"))


def results(r):
    return dict(games=r.get("games"), wins=r.get("w"), draws=r.get("d"),
                losses=r.get("l"), score_pct=r.get("scorePct"))


def telemetry(row, prefix=""):
    fields = {prefix + key: row.get(k) for k, key in MEASURES.items()}
    fields[prefix+"acpl_lo95"], fields[prefix+"acpl_hi95"] = row.get("acplCI") or [None, None]
    return fields


def direct_csv(data):
    for r, leg in opponents(data):
        m = leg or {}
        yield dict(engine=display(FISH), engine_id=FISH,
                   **{"opponent_"+k:v for k, v in identity(r).items()},
                   status="complete" if leg else "pending", test_id=m.get("id"),
                   replay=f"?games={int(m['id'])}" if leg else None, verified=m.get("verified"),
                   book=m.get("book"), jobs=m.get("jobs"), **results(m),
                   direct_elo_delta=m.get("delta"), direct_elo_lo95=m.get("lo"), direct_elo_hi95=m.get("hi"),
                   **telemetry(m.get("devStats", {}), "jepafish_"),
                   **telemetry(m.get("baseStats", {}), "opponent_"))


def write_csv(data: dict, folder: Path) -> tuple[Path, Path]:
    """Export all player and direct rows. Blank cells denote unavailable values."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    field, direct = folder / "field.csv", folder / "opponents.csv"
    main = [dict(**identity(r), **results(r), **telemetry(r), source=r.get("source"), notes=r.get("notes"))
            for r in ordered(data)]
    for path, rows in ((field, main), (direct, list(direct_csv(data)))):
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return field, direct
