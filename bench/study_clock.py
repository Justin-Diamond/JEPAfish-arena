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
    aligned = read(ROOT/"public/arena384/fixed-field.json")
    names = read(ROOT/"arena-names.json")
    ref = read(ROOT/"bench/cci-ltc.json")
    assert aligned["final"] and aligned["counts"]["games"] == 17100
    assert aligned["flags"] == 0 and aligned["flagToleranceMs"] == 250
    assert aligned["tc"] == "60+0.6" and aligned["methods"]["repetitions"] == 5000
    assert len(aligned["matches"]) == 171 and all(m["games"] == 100 and m["verified"] for m in aligned["matches"])
    cal = aligned["calibration"]
    assert {a["name"]:a["elo"] for a in cal["anchors"]} == {name:info["rating"] for name,info in ref["engines"].items()}
    ref["mean_offset"] = cal["offset"]
    def results(event):
        with (ROOT/f"public/study-data/{event}-opponents.csv").open(encoding="utf8") as stream:
            return {r["opponent"]:r for r in csv.DictReader(stream)}
    slow, fast = results("fixed"), results("fixed-speed")
    rows, h2h = {}, {}
    for r in aligned["rows"]:
        name = names.get(r["name"],r["name"])
        assert r["games"] == 1800 and r["flags"] == 0
        rows[name] = dict(raw=r["name"],rank=r["rank"],wins=r["w"],draws=r["d"],losses=r["l"],
                          score_pct=r["scorePct"],ms_per_move=r["ms"],depth=r["depth"],
                          nodes_per_move=r["nodes"],estimate=r["estimate"],ci95=r["openingCI"])
        if name == FISH:
            continue
        x = slow[name]
        mid = int(x["game_list"].split("=")[-1])
        m = next(m for m in aligned["matches"] if m["id"] == mid)
        assert m["dev"] == "Super JEPAfish" and m["base"] == r["name"]
        h2h[name] = dict(match_id=mid,wins=m["w"],draws=m["d"],losses=m["l"],score_pct=m["scorePct"],
                         score_lo95=float(x["lo95"]),score_hi95=float(x["hi95"]),score_20ms_pct=float(fast[name]["score_pct"]),
                         fish=m["devStats"],opponent=m["baseStats"])
    return dict(games=17100,tc=aligned["tc"],resamples=5000,method=aligned["methods"],
                reference=ref,clock=dict(flags=0,margin_ms=250),
                benchmark_gap=aligned["poolGaps"]["superVsRegularBenchmark"],standings=rows,opponents=h2h)


def label(name):
    return escape({LIMITED: "Stockfish 19 (2,400)", "Stockfish 19": "Stockfish 19 (full)",
                   "Lc0 0.32.1": "Lc0 0.32.1 (CPU)"}.get(name,name))


def record(r):
    return f'{r["wins"]} / {r["draws"]} / {r["losses"]}'


def appendix(table, data, models):
    field = []
    h2h = []
    for name, row in data["standings"].items():
        model = models[row["raw"]]
        lo, hi = row["ci95"]
        field.append([row["rank"],label(name),f'{row["estimate"]:,.0f}',f'{lo:,.0f}–{hi:,.0f}',
                      record(row),f'{row["score_pct"]:.2f}%',f'{row["ms_per_move"]:,.1f}',
                      f'{row["depth"]:.2f}' if row["depth"] is not None else "—",f'{model["parameters"]:,}',f'{model["mb"]:.2f}'])
        if name==FISH:
            continue
        match = data["opponents"][name]
        link = f'<a href="./?games={match["match_id"]}">{label(name)} ({row["estimate"]:,.0f})</a>'
        def pair(metric, spec):
            return " / ".join(format(match[who][metric], spec) if match[who][metric] is not None else "—" for who in ("fish","opponent"))
        h2h.append([row["rank"], link, record(match), f'{match["score_pct"]:.1f}%',
                    f'{match["score_lo95"]:g}–{match["score_hi95"]:g}%',pair("ms",",.1f"),
                    pair("depth",".2f"),f'{match["score_20ms_pct"]:.1f}%'])
    assert len(field)==19 and len(h2h)==18
    ranking = table(["#","Engine","Elo","95% interval","W / D / L","Score","ms/move","Depth","Parameters","MB"],field)
    scores = table(["#","Opponent","W / D / L","Score","95% interval","ms/move","Depth","20 ms"],h2h)
    return f"""<section class="full standings tournament"><h2>Appendix A · Main Arena standings</h2>
<p><b>JEPAfish ranked 11th of 19 at an estimated 2,708 Elo.</b> The rated field includes 17 external entries, JEPAfish and NNUE Benchmark (2,695). Its 171 pairings used 50 openings with colors reversed. All 17,100 rated games finished without a time forfeit.</p>
{ranking}
<p class="caption">Draws earn half a point. Time includes communication. Engines report depth differently. A dash indicates missing depth. MB uses decimal units. Lc0 (2,603) used network 791556 on a CPU.</p>
<div class="prose"><h3>Time control and hardware</h3>
<p>Each side started with 60 seconds and gained 600 ms per accepted move. The clock charged elapsed time with a common 250 ms tolerance beyond zero. The 1,800 new games ran Windows builds of both primary engines under Wine. Stockfish 19 ran on Linux. Engines used one thread and 16 MiB of hash where supported. Games ended by 300 plies without score adjudication.</p>
<h3>How the rating scale works</h3>
<p>The Bradley–Terry fit spreads one virtual draw per engine across opponents. Five matching releases on the Computer Chess Index (CCI) list [18] at this clock set a common offset of +522.29 Elo. CCI did not rate JEPAfish directly.</p>
<p>Each of 5,000 resamples drew 50 openings with replacement, retaining all opponents and both colors. The fit and offset were recalculated each time. Intervals exclude uncertainty from transferring the CCI scale across hardware and fields.</p></div>
<footer><a href="./?leaderboard=1">Standings</a><a href="./study-data/fixed-field.csv">Table data</a><a href="./study-data/fixed-benchmark.zip">NNUE games</a><a href="./study-data/clock-study.json">Rating inputs</a><a href="./JEPAfish-60s-PGN.zip">Original archive</a></footer></section>
<section class="full standings tournament matches"><h2>Appendix B · JEPAfish against each opponent</h2>
<p>JEPAfish scored 719.5 of 1,800 points (39.97%) with 657 wins, 125 draws and 1,018 losses. Each opponent links to 100 games. The final column shows the earlier speed event.</p>
{scores}
<p class="caption">Ranks refer to opponents. Records and scores are from JEPAfish’s perspective. Time and depth list JEPAfish first. The 95% score intervals resample opening pairs.</p>
<div class="prose"><h3>How close was NNUE Benchmark (2,695)?</h3>
<p>JEPAfish scored <a href="./?games=94000">51.5% (95% interval 45–58%)</a>. Across the field it led 2,708 to 2,695, a gap of +12.5 Elo (95% interval −20.5 to +43.2). Both engines use the same evaluator design, labels and classical rules. This comparison combines predictive training and live window selection. It does not establish a strength advantage.</p>
<h3>Two strength settings</h3>
<p>Stockfish 19 (2,320) played at the 2,400 setting. JEPAfish scored <a href="./?games=876">85.5%</a> against it. Unrestricted Stockfish (3,628) ranked first and <a href="./?games=878">won 99 games and drew one</a> against JEPAfish.</p>
<h3>How the field affects Elo</h3>
<p>Of JEPAfish’s rated games, 1,700 were against external entries and 100 against its non-JEPA benchmark. The leaderboard refits each additional variant against the same 17 external entries and its matched control when available. Only external games count for unpaired entries such as Oracle (1,298).</p>
<p>The choice of field followed testing. Using the former four-label control and all 27 entries in the <a href="./study-data/long-field.csv">full archive fit</a> gives JEPAfish 2,672 Elo and a −10.6 gap to that control (2,682) [−34.4, +12.6]. Removing all internal opponents gives 2,725. The small lead in the main comparison depends on the pool.</p>
<h3>Comparing clocks</h3>
<p>At a flexible <a href="./?leaderboard=1&amp;event=speed">20 ms per move</a>, JEPAfish placed ninth of 19 at 2,556* Elo (95% opening interval 2,529–2,583), 81.5 ahead of NNUE Benchmark (2,474*). * All Speed Chess ratings are provisional because 20 ms is not a standard CCI time control. Each speed pool fixes Stockfish 19 at its 2,400 setting to 2,400 Elo. The interval assumes that reference is exact. Compare gaps within each event.</p></div>
<footer><a href="./study-data/fixed-opponents.csv">Head-to-head data</a><a href="./?openbench=1&amp;event=speed">Speed Chess archive</a><a href="./JEPAfish-OpenBench-PGN.zip">Original speed archive</a></footer></section>"""


if __name__=="__main__":
    OUT.write_text(json.dumps(snapshot(), indent=2, ensure_ascii=False)+"\n",encoding="utf8")
