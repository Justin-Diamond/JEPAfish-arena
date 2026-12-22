"""Fit the 27-player long event locally. Never update the published site.

The default run writes only the CCI preview. --archive also stages replays
and PGNs. --check verifies the last staged archive, even if more results
have since arrived. --final requires all 35,100 audited games.
"""
import argparse
from datetime import datetime
from itertools import combinations
import json

from four_ratings import active_draws
import ltc_archive as archive
from ltc_full_field import OUT, OLD_LEGS
import ltc_standings as standings
import numpy as np
import publish_clocks as clocks

DEST = OUT / "preview"


def snapshot():
    """Read one coherent set of complete 100-game matches and audit receipts."""
    plan = standings.read(OUT / "plan.json")
    players = tuple(plan["players"])
    schedule = set(map(frozenset, combinations(players, 2)))
    assert len(players) == len(set(players)) == 27 and len(schedule) == 351
    assert plan["tc"] == "60+0.6" and plan["time_margin_ns"] == 250_000_000
    assert len(plan["openings"]) == len(set(plan["openings"])) == 50
    matches = standings.matches_in_progress(OUT, schedule, plan["tc"], sorted(plan["openings"]))
    retained = {m["reused_id"]: (m["dev"], m["base"]) for m in plan["matches"] if "reused_id" in m}
    assert len(retained) == OLD_LEGS and set(retained) == archive.IDS
    for mid, pair in retained.items():
        row = matches[frozenset(pair)]
        assert (row["id"], row["dev"], row["base"]) == (mid, *pair)
    assert len(set(m["id"] for m in matches.values())) == len(matches)
    return players, matches


def connected(players, matches):
    """Rate only the connected component containing all five anchors."""
    joined = {next(iter(clocks.REFS))}
    while True:
        before = len(joined)
        for key in matches:
            if key & joined:
                joined.update(key)
        if len(joined) == before:
            break
    assert set(clocks.REFS) <= joined
    names = tuple(n for n in players if n in joined)
    return names, {k: m for k, m in matches.items() if k <= joined}


def estimate(players, matches):
    names, active = connected(players, matches)
    final = len(matches) == 351
    starts = sorted(next(iter(active.values()))["scores"])
    values = standings.ratings(names, active, 0., starts, active_draws() if final else None)
    anchors = {name: pair[0] for name, pair in clocks.REFS.items()}
    target = np.mean(list(anchors.values()))
    cols = [names.index(n) for n in anchors]
    aligned = values + (target - values[:, cols].mean(axis=1))[:, None]
    np.testing.assert_allclose(aligned[:, cols].mean(axis=1), target)
    rows = []
    for i, name in enumerate(names):
        results = [standings.oriented(m, name) for k, m in active.items() if name in k]
        record = standings.record(*(sum(t[k] for t in results) for k in ("wins", "draws", "losses")))
        low, high = standings.interval(aligned[:, i])
        rows.append(dict(rank=1+int(sum(aligned[0] > aligned[0, i]+1e-7)), engine=name,
                         estimate=standings.estimate(aligned[:, i]), opening_lo95=low,
                         opening_hi95=high, **record, reference=anchors.get(name)))
    gap = aligned[:, names.index("JEPAfish")] - aligned[:, names.index("NNUE Benchmark")]
    return dict(updated=datetime.now().astimezone().isoformat(timespec="seconds"),
                final=final, provisional=not final, method="CCI E1 LTC", source=clocks.SOURCE,
                clock="60+0.6", flag_tolerance_ms=250, audited_only=True, reference=anchors,
                snapshot_date="2026-12-21", resamples=len(values)-1, expected_games=35100,
                matches=len(matches), games=len(matches)*100, rated_games=len(active)*100,
                flags=sum(m[s+"_stats"]["flags"] for m in matches.values() for s in ("dev", "base")),
                players=len(players), rated_players=len(names), gap=standings.estimate(gap),
                gap_interval=standings.interval(gap), rows=sorted(rows, key=lambda r:r["rank"]))


def final_package(matches, report, destination):
    """Rebuild complete public-format research files in the private staging folder."""
    assert report["final"] and report["games"] == 35100 and len(matches) == 351
    speed = clocks.read(clocks.OUTPUT / "original-field.json")
    table = {**report, "matches":matches, "tc":report["clock"],
             "scale_mean":sum(r["elo"] for r in speed["rows"])/len(speed["rows"])}
    data = destination / "study-data"
    pool = destination / "arena384"
    data.mkdir(exist_ok=True)
    pool.mkdir(exist_ok=True)
    path = data / "clock-pairs.json"
    clocks.collect(speed, run=OUT, destination=path, table=table)
    source = clocks.read(path)
    assert len(source["scores"]) == 702
    lines = standings.worker.BOOK.read_text(encoding="utf8").splitlines()
    book = [s for s in lines if s.strip() and not s.startswith("#")]
    assert sorted(s.split("|")[0].strip() for s in book) == source["openings"]
    source["bookPlies"] = np.mean([len(s.split("|")[-1].split()) for s in book])
    field = clocks.primary(source, speed)
    summary = clocks.evaluate("long", field, source, active_draws(), data=data, output=pool)
    assert field["flags"] == report["flags"]
    estimates = {r["engine"]:r for r in report["rows"]}
    for row in field["rows"]:
        expected = estimates[clocks.label(row["name"])]
        assert row["estimate"] == expected["estimate"]
        assert row["openingCI"] == [expected["opening_lo95"], expected["opening_hi95"]]
    assert field["poolGaps"]["superVsRegularBenchmark"]["delta"] == report["gap"]
    summary["speed"] = clocks.read(clocks.ROOT / "arena-summary.json")["speed"]
    clocks.save(destination / "arena-summary.json", summary, True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--archive", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--final", action="store_true")
    config = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    players, matches = snapshot()
    ordered = sorted(matches.values(), key=lambda r: r["id"])
    pool = DEST / "arena384"
    pgns = DEST / "JEPAfish-60s-PGN.zip"
    marker = DEST / "archived-ids.json"
    if config.check:
        ids = clocks.read(marker)
        chosen = [m for m in ordered if m["id"] in ids]
        assert [m["id"] for m in chosen] == ids
        archive.export_matches(chosen, True, run=OUT, pool=pool, pgns_zip=pgns)
        return
    if config.final and len(matches) != 351:
        parser.error(f"Only {len(matches)} of 351 matches are audited, final export withheld")
    report = estimate(players, matches)
    DEST.mkdir(exist_ok=True)
    standings.write(DEST / "cci.json", json.dumps(report, indent=2, allow_nan=False))
    standings.write(DEST / "cci.csv", standings.csv_text(report["rows"]))
    fish = next(r for r in report["rows"] if r["engine"] == "JEPAfish")
    print("Final" if report["final"] else "Provisional", f'{report["games"]:,}/35,100 verified games,',
          f'{report["rated_players"]} connected engines, JEPAfish {fish["estimate"]:.2f},',
          f'gap vs NNUE {report["gap"]:+.2f}', flush=True)
    if config.final:
        final_package(ordered, report, DEST)
    if config.archive or config.final:
        pool.mkdir(exist_ok=True)
        archive.export_matches(ordered, False, run=OUT, pool=pool, pgns_zip=pgns)
        clocks.save(marker, [m["id"] for m in ordered])


if __name__ == "__main__":
    main()
