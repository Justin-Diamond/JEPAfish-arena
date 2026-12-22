"""Build the whitepaper's two long-clock tables from the audited Arena.

Run this script directly to refresh the small public snapshot. The HTML, Word
and PDF generators read the snapshot so they don't require private replay files.
"""
from pathlib import Path
import csv
import json
from html import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public/study-data/clock-study.json"
RAW = ROOT / "runs/arena-ltc-250"
FISH, NNUE, LIMITED = "JEPAfish", "NNUE Benchmark", "Stockfish 19 (2400)"
CCI = "https://computer-chess-index.github.io/cci/CCIRatings2.html"


def read(p):
    return json.loads(p.read_bytes())


def snapshot():
    final = read(RAW/"standings.json")
    aligned = read(ROOT/"public/arena384/long-field.json")
    public = {"Super JEPAfish": FISH, "Classic Benchmark NNUE": NNUE}
    estimates = {public.get(r["name"], r["name"]): r for r in aligned["rows"]}
    ref = read(ROOT/"bench/cci-ltc.json")
    assert aligned["calibration"]["source"] == "CCI E1 LTC"
    assert aligned["calibration"]["offset"] == ref["mean_offset"]
    assert {a["name"]:a["elo"] for a in aligned["calibration"]["anchors"]} == {
        name:info["rating"] for name,info in ref["engines"].items()}
    assert ref["url"] == CCI and ref["published"] == "2026-12-21"
    assert final["final"] and final["audited_only"] and final["complete"] == 78
    assert final["tc"] == aligned["tc"] == "60+0.6" and final["flag_tolerance_ms"] == 250
    assert final["games"] == aligned["counts"]["games"] == 7800
    assert final["resamples"] == aligned["methods"]["repetitions"] == 5000
    assert len(ref["engines"]) == 5 and not {FISH, NNUE, LIMITED}.intersection(ref["engines"])
    assert all(m["games"] == 100 and m["done"] for m in final["matches"])
    assert len(list((RAW / "verified").glob("*.txt"))) == 78
    with (RAW / "clock-review.csv").open(encoding="utf8") as stream:
        clocks = {row["engine"]: row for row in csv.DictReader(stream)}
    with (RAW / "clock-matches.csv").open(encoding="utf8") as stream:
        games = list(csv.DictReader(stream))
    assert len(games) == 78 and len(clocks) == 13
    assert all(int(row["games"]) == 1200 and int(row["flags"]) == 0 for row in clocks.values())
    assert [name for name, row in clocks.items() if int(row["games_past_zero"])] == ["Lc0 0.32.1"]
    lc0 = clocks["Lc0 0.32.1"]
    assert int(lc0["games_past_zero"]) == sum(int(row["games_over_zero"]) for row in games) == 78
    assert sum(int(row["changed_results"]) for row in games) == 64
    assert float(lc0["largest_accepted_overrun_ms"]) == 213.42
    rows = {}
    for item in final["rows"]:
        name = item["engine"]
        assert item["games"] == 1200 and item["flags"] == 0
        assert int(clocks[name]["moves"]) == item["moves"]
        rows[name] = dict({k:item[k] for k in ("rank","wins","draws","losses","score_pct","ms_per_move","depth","nodes_per_move")},
                          estimate=estimates[name]["estimate"],ci95=estimates[name]["openingCI"])
    assert rows[FISH]["rank"] == 8 and rows[FISH]["estimate"] == 2664.26
    h2h = {}
    for opp in final["opponents"]:
        name = opp["opponent"]
        m = next(x for x in final["matches"] if x["id"] == opp["match_id"])
        assert m["dev"] == FISH and m["base"] == name
        item = {k:opp[k] for k in ("match_id","wins","draws","losses","score_pct","score_lo95","score_hi95","score_20ms_pct")}
        for side,label in (("dev","fish"), ("base","opponent")):
            s = m[side+"_stats"]
            item[label] = dict(ms=round(s["wall_ns"]/s["moves"]/1e6,3),depth=round(s["depth_sum"]/s["depth_count"],3),
                               nps=round(s["nodes"]/s["wall_ns"]*1e9) if "nodes" in s else None)
        h2h[name] = item
    assert len(h2h)==12
    return dict(games=7800,tc=final["tc"],resamples=final["resamples"],seed=final["seed"],
                method="Equal-weight mean of published minus Arena ratings for the matched releases on the CCI list. "
                       "For each of 5,000 opening resamples, refit the Arena and recompute the offset. "
                       "Intervals hold the published references fixed and omit cross-pool uncertainty.",
                reference=ref,
                clock=dict(flags=0,margin_ms=250,grace_games=78,grace_engine="Lc0 0.32.1",
                           largest_accepted_overrun_ms=213.42,strict_replay_outcomes_changed=64),
                benchmark_gap=final["gap"], standings=rows, opponents=h2h)


def label(name):
    return escape({LIMITED: "Stockfish 19 (2,400)", "Stockfish 19": "Stockfish 19 (full)",
                   "Lc0 0.32.1": "Lc0 0.32.1 (CPU)"}.get(name,name))


def record(r):
    return f'{r["wins"]} / {r["draws"]} / {r["losses"]}'


def appendix(table, data, models):
    field = []
    h2h = []
    for name, row in data["standings"].items():
        model = models[{"JEPAfish":"Super JEPAfish", "NNUE Benchmark":"Classic Benchmark NNUE"}.get(name,name)]
        lo, hi = row["ci95"]
        field.append([row["rank"],label(name),f'{row["estimate"]:,.0f}',f'{lo:,.0f}–{hi:,.0f}',
                      record(row),f'{row["score_pct"]:.2f}%',f'{row["ms_per_move"]:,.1f}',
                      f'{row["depth"]:.2f}',f'{model["parameters"]:,}',f'{model["mb"]:.2f}'])
        if name==FISH:
            continue
        match = data["opponents"][name]
        link = f'<a href="./?games={match["match_id"]}">{label(name)}</a>'
        def pair(metric, spec):
            return " / ".join(format(match[who][metric], spec) for who in ("fish","opponent"))
        h2h.append([row["rank"], link, record(match), f'{match["score_pct"]:.1f}%',
                    f'{match["score_lo95"]:g}–{match["score_hi95"]:g}%',pair("ms",",.1f"),
                    pair("depth",".2f"),f'{match["score_20ms_pct"]:.1f}%'])
    assert len(field)==13 and len(h2h)==12
    ranking = table(["#","Engine","Elo","95% interval","W / D / L","Score","ms/move","Depth","Parameters","MB"],field)
    scores = table(["#","Opponent","W / D / L","Score","95% interval","ms/move","Depth","20 ms"],h2h)
    return f"""<section class="full standings tournament"><h2>Appendix A · Main Arena standings</h2>
<p><b>JEPAfish placed eighth of 13 with an estimated 2,664 Elo.</b> Each engine played 100 games against each of 12 opponents. Every pair played the same 50 openings with colors reversed. OpenBench [17] recorded 78 matches and 7,800 games. The audit verified the moves, clocks and results for all of them.</p>
{ranking}
<p class="caption">W / D / L gives wins, draws and losses. Draws earn half a point. Wall time includes communication. The engines report depth in different ways. MB measures file size in decimal megabytes. Weiss uses classical evaluation and has no learned parameters. Lc0 is Leela Chess Zero with network 791556 on a CPU.</p>
<div class="prose"><h3>Time control and hardware</h3>
<p>Under the Main Arena’s standard time control (60 + 0.6), each side starts with 60 seconds after the opening and gains 600 ms after each accepted move. The clock charges the full elapsed time. A player forfeits on time at 250 ms past zero unless the opponent lacks mating material. All engines had the same tolerance.</p>
<p><b>Zero timeouts in 7,800 games.</b> Only Lc0 used the tolerance, in 78 games. Its largest accepted overrun was 213.42 ms. Ending games at the first crossing of zero would change 64 results if the moves stayed identical. Engines might manage a stricter clock differently.</p>
<p>Ten shared AMD hosts ran up to eight games each under Wine on Linux. Each pairing contributed five opening pairs per host. Engines used one thread and 16 MiB of hash where supported. The runner allowed up to 300 plies and never adjudicated by score.</p>
<h3>How the Elo scale works</h3>
<p>The Arena fit a Bradley–Terry model with one virtual draw per engine spread across all opponents. The Computer Chess Index (CCI) lists five matching releases on one thread at the same clock [18]. Their published ratings were Stockfish 19 (3,640), PlentyChess 8 (3,602), Reckless 0.9.0 (3,613), Berserk 14 (3,567) and Koivisto 9 (3,406).</p>
<p>Adding their mean published minus local difference (+397.07) to every local rating preserves all ranks and gaps. The Arena estimates JEPAfish’s rating. CCI did not test it. All five references finished ahead of JEPAfish. CCI uses different hardware, openings and opponents.</p>
<p>Each of 5,000 resamples drew 50 openings with replacement, kept both colors and all pairings together, then refit the ratings and offset. The 95% intervals reflect variation across openings. They hold the published ratings fixed and exclude uncertainty in transferring the scale.</p></div>
<footer><a href="./?leaderboard=1">Standings</a><a href="./study-data/long-field.csv">Table data</a><a href="./study-data/clock-study.json">Clock audit and rating inputs</a><a href="./JEPAfish-60s-PGN.zip">All 7,800 games</a></footer></section>
<section class="full standings tournament matches"><h2>Appendix B · JEPAfish against each opponent</h2>
<p>JEPAfish scored 414 of 1,200 points (34.5%) with 358 wins, 112 draws and 730 losses. Select an opponent to replay that match. The table covers the Main Arena. The last column gives JEPAfish’s score against the same opponent in Speed Chess (20 ms).</p>
{scores}
<p class="caption">The first column gives the opponent’s rank. Results are from JEPAfish’s perspective. The paired time and depth columns list JEPAfish first. The 95% intervals resample whole opening pairs. A short match can miss rare wins or losses.</p>
<div class="prose"><h3>How close was NNUE Benchmark?</h3>
<p>In their <a href="./?games=877">100 games</a>, JEPAfish scored 51% (95% interval 43–58.5%). The full-field gap was +6.2 Elo [−25.1, +35.5]. JEPAfish finished ahead in 65.5% of opening resamples, tied in 1.5% and behind in 33.0%. These frequencies describe sensitivity to the openings. Neither comparison establishes a stronger player.</p>
<p>In that match JEPAfish searched 1.86 million nodes per second against 1.73 million for NNUE Benchmark. At roughly 1.07 seconds per move, it searched 7.2% more nodes per move and reached 0.16 ply deeper on average. Greater throughput alone cannot identify a benefit from JEPA. The networks and search windows also differ.</p>
<h3>Two settings for Stockfish 19</h3>
<p>At the <a href="https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html#how-do-skill-level-and-uci-elo-work">2,400 setting</a>, Stockfish deliberately weakens move selection. The setting was not an anchor. It earned an estimated 2,278 Elo here. JEPAfish scored <a href="./?games=876">85.5%</a> against it. With the limiter off, the same binary ranked first and <a href="./?games=878">won 99 games and drew one</a> against JEPAfish.</p>
<h3>Comparing time controls</h3>
<p>The earlier <a href="./?leaderboard=1&amp;event=speed">Speed Chess event</a> used a flexible 20 ms target per move with no penalty for late moves. Its 27 engines played 35,100 games. JEPAfish placed ninth and led NNUE Benchmark by 52.7 Elo across that field. The 20 ms ratings use the same five references from CCI’s 8 s + 80 ms list as a rough proxy [18]. No CCI clock matches 20 ms per move. Hardware and concurrency also changed. The absolute ratings across events cannot establish a strength change.</p>
<p>Refitting the earlier scores using only these 13 entrants gives JEPAfish a +39.1 Elo lead over NNUE Benchmark. Its lead narrowed by 32.9 points in the Main Arena. The paired 95% interval for the change [−71.4, +3.2] includes zero. Separate rating anchors cannot explain this change in the gap.</p></div>
<footer><a href="./study-data/long-opponents.csv">Head-to-head data</a><a href="./?leaderboard=1&amp;event=speed">Speed Chess standings</a><a href="./JEPAfish-OpenBench-PGN.zip">Speed Chess games</a></footer></section>"""


if __name__=="__main__":
    OUT.write_text(json.dumps(snapshot(), indent=2, ensure_ascii=False)+"\n",encoding="utf8")
