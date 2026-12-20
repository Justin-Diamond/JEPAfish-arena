"""Render the public research narrative from the audited snapshot and paired controls."""
from base64 import b64encode
from html import escape
import json
import math
import re

from training_returns import ROOT, SIZES, GAMES, summarize
from curve import cubic_segments

FISH = "JEPAfish"
BENCH = "Benchmark NNUE"
GPT = "ChessDux"
REPO = "https://github.com/Justin-Diamond/JEPAfish/blob/main/"
SITE = "https://justin-diamond.github.io/JEPAfish/"


def read(path):
    return json.loads((ROOT/path).read_bytes())


def table(caption, labels, rows):
    body = []
    for name, *items in rows:
        assert len(items) + 1 == len(labels)
        style = "fish" if name == FISH else "control" if name == BENCH else ""
        body.append(f'<tr class="{style}"><th scope="row">{name}</th>'
                    + "".join(f"<td>{v}</td>" for v in items) + "</tr>")
    return ('<div class="study-table" tabindex="0" role="region" aria-label="' + escape(caption) +
            '"><table><caption><span>' + caption + '</span>' +
            '</caption><thead><tr>' + "".join(f'<th scope="col">{v}</th>' for v in labels) +
            '</tr></thead><tbody>' + "".join(body) + '</tbody></table></div>')


def card(row):
    mark = "jepafish.png" if row["name"] == FISH else "logos/benchmark-nnue.svg"
    mime = "png" if mark.endswith("png") else "svg+xml"
    logo = b64encode((ROOT/"public"/mark).read_bytes()).decode()
    bars = "".join(f'<i style="width:{100*row[k]/row["games"]:.4f}%"></i>' for k in "wdl")
    return f"""<article><h4><img alt="" src="data:image/{mime};base64,{logo}">{row['name']}</h4>
        <b>{row['elo']:,} Elo</b> &nbsp; · &nbsp; Rank {row['rank']} of 18
        <small>95% interval {row['eloLo']:,}–{row['eloHi']:,} · {row['scorePct']:.2f}% score</small>
        <div class="meter" aria-hidden="true">{bars}</div>
        <small>{row['w']:,} wins · {row['d']:,} draws · {row['l']:,} losses</small></article>"""


def signed(x, digits=1):
    return f"{x:+.{digits}f}".replace("-", "−")


def elo(results):
    lo, mid, hi = results["openbench_elo_lower_point_upper"]
    return f"{signed(mid,0)} [{signed(lo,0)}, {signed(hi,0)}]"


def score(row):
    return f"{row['w']}–{row['d']}–{row['l']}"


def abstract(fish, bench, paired, decisions):
    """Use tournament strength and controlled intervention results at their respective budgets."""
    assert fish["games"] == bench["games"] == 1700
    assert paired["opponents"] == 16
    gap = read("bench/field_gap.json")
    assert abs(fish["elo"] - bench["elo"] - gap["delta"]) < 1
    delta = paired["deltaPp"]
    if paired["loPp"] <= 0 <= paired["hiPp"]:
        conclusion = "The paired results leave the strength difference uncertain."
    elif delta > 0:
        conclusion = "The paired results favor JEPAfish against this field."
    else:
        conclusion = "The paired results favor Benchmark NNUE against this field."
    times = read("bench/efficiency.json")["budgets"]
    overhead = [times[tag]["summary"]["forecast"]["ms_change_pct"] for tag in ("N8000", "N60000")]
    blend = read("bench/isolate_blend.json")["results"]
    full = read("bench/isolate_full.json")["results"]
    blend_pct = (blend["wins"] + blend["draws"]/2)/4
    changed = decisions["summary"][1]
    assert (changed["earlier"], changed["later"]) == ("trained", "forecast")
    lo, hi = changed["interval_cp"]
    effect = ("Stockfish 19 found no clear average gain or loss" if lo <= 0 <= hi else
              "Stockfish 19 favored the forecast on average" if lo > 0 else
              "Stockfish 19 favored the engine without forecasts on average")
    return f"""<p><strong>JEPAfish ranked {fish['rank']} out of 18 at {fish['elo']:,} estimated Elo</strong>
        with {fish['w']:,} wins, {fish['d']:,} draws and {fish['l']:,} losses in {fish['games']:,} games
        at 20 ms per move. Its {fish['parameters']:,} parameters combine an efficiently updatable
        neural evaluator with three predictors trained to forecast future positions in embedding space.
        Benchmark NNUE, trained on the same million games, reached {bench['elo']:,} Elo with
        {bench['parameters']:,} parameters. The joint rating difference for JEPAfish was
        <strong>{signed(gap['delta'],2)} Elo</strong> (paired 95% interval
        {signed(gap['lo'],2)} to {signed(gap['hi'],2)}).</p>
        <p>Against the same {paired['opponents']} opponents, the difference in score was
        <strong>{signed(delta,2)} percentage points</strong> for JEPAfish
        (paired 95% interval {signed(paired['loPp'],2)} to {signed(paired['hiPp'],2)}).
        {conclusion} With the same rules and search at 8,000 nodes per move, predictive training
        and forecasts together measured {elo(full)} Elo relative to Benchmark NNUE in 400 games.
        In a separate fixed-node test, enabling forecasts changed
        {changed['changed']:,} of {decisions['positions']:,} choices.
        {effect} across those positions. Forecasts added {overhead[0]:.1f}% to the time at 8,000 nodes and
        {overhead[1]:.1f}% at 60,000. Their clearest benefit was a 9–16% drop in future concept error
        compared with carrying the present estimates forward. In a separate test the static score blend
        earned {blend_pct:g}% against using neural value alone with the same forecasts.
        JEPAfish swept the two external JEPA players tested and beat ChessDux and TinyPawn David.
        Smallbrain 7 was far stronger with a similar parameter count. No global ranking was established.</p>"""


def direct(match, paired):
    interval = "The interval includes a tie." if match["lo"] <= 0 <= match["hi"] else ""
    shared = ("The interval includes zero, so this sample leaves the advantage uncertain."
              if paired["loPp"] <= 0 <= paired["hiPp"] else "")
    return f"""<p><strong>Against Benchmark NNUE</strong>, JEPAfish recorded
        {match['w']} wins, {match['d']} draws and {match['l']} losses in
        <a href="{match['url']}">100 games</a>. Its {match['scorePct']:g}% score corresponds to
        {signed(match['delta'])} Elo in this pairing, with a 95% interval from {signed(match['lo'])}
        to {signed(match['hi'])}. {interval}</p>
        <p><strong>Against the same {paired['opponents']} external opponents</strong>, JEPAfish scored
        {paired['fishScorePct']:.2f}% and Benchmark NNUE scored {paired['benchmarkScorePct']:.2f}%.
        The difference was {signed(paired['deltaPp'],2)} percentage points
        (paired 95% interval {signed(paired['loPp'],2)} to {signed(paired['hiPp'],2)}). {shared}
        This comparison gives each engine the same opponents. The leaderboard also counts their direct match.</p>"""


def chart(stats):
    """Two piecewise cubic curves on a linear game axis. Keep adjacent labels on opposite sides of the lines."""
    xs = [88+540*(n-GAMES[0])/(GAMES[-1]-GAMES[0]) for n in GAMES]
    def y(v):
        return 52+(1.45-v)*700
    parts = ['<figure class="learning-curve"><span class="chart-tag">Fixed capacity · 201,481 evaluator parameters each</span>',
             '<h4>How far was the neural score from the annotated evaluation?</h4>',
             '<div class="legend"><span>● JEPA-trained NNUE</span><span>◆ Benchmark NNUE</span></div>',
             '<svg viewBox="0 0 700 354" role="img" aria-labelledby="mae-title mae-desc">',
             '<title id="mae-title">Mean absolute error in pawns by training games</title>',
             '<desc id="mae-desc">The two training curves nearly overlap. The exact values are in the following table.</desc>']
    for v in (1.45,1.40,1.35,1.30,1.25,1.20,1.15):
        parts.append(f'<path class="grid" d="M62 {y(v)}H660"/><text class="ticks" text-anchor="end" x="53" y="{y(v)+5}">{v:.2f}</text>')
    for x, label in zip(xs, ("48k","148k","298k","1M")):
        parts.append(f'<text class="ticks" text-anchor="middle" x="{x}" y="308">{label}</text>')
    parts.append('<text x="350" y="341" text-anchor="middle" class="ticks">Training games · linear scale</text>')
    for k, color, label in (("baseline","#91d3ca",BENCH),("jepa","#e8c08a","JEPA-trained NNUE")):
        values = [s[k]["mae_pawns"] for s in stats]
        points = f"M{xs[0]:.2f},{y(values[0]):.2f}" + "".join(
            " C" + " ".join(f"{v:.2f}" for v in segment)
            for segment in cubic_segments(xs,[y(v) for v in values]))
        dash = 'stroke-dasharray="7 5"' if k == "baseline" else ""
        parts.append(f'<path d="{points}" stroke="{color}" stroke-width="3" fill="none" {dash}/>')
        for n, x, v in zip(GAMES,xs,values):
            h = y(v)
            shape = (f'<circle class="point" cx="{x}" cy="{h}" r="4.5"/>' if k=="jepa" else
                     f'<path class="point" d="M{x} {h-8}l8 8-8 8-8-8z"/>')
            dy = -16 if k == "jepa" else 29
            tip = f"{label} · {n:,} games · {v:.5f} pawns"
            parts.append(f'<g fill="{color}" tabindex="0" aria-label="{tip}"><title>{tip}</title>{shape}'
                         f'<text class="labels" text-anchor="middle" x="{x}" y="{h+dy}">{v:.3f}</text></g>')
    parts.append('</svg><figcaption>Lower is better. The vertical axis shows mean absolute error in pawns on the same validation games. Dots and diamonds are measurements. Shape-preserving cubic polynomials connect adjacent points on a linear game-count axis. The curves describe no additional runs and make no prediction beyond one million games.</figcaption></figure>')
    return "".join(parts)


def rating_chart(gains):
    """Show the uncertainty in each separate 400-game comparison."""
    def x(v):
        return 185 + 3.7*v
    parts = ['<figure class="learning-curve"><span class="chart-tag">8,000 nodes per move · forecast scoring off</span>',
             '<h4>How much stronger was each new evaluator?</h4>',
             '<div class="legend"><span>● JEPA-trained NNUE</span><span>◆ Benchmark NNUE</span></div>',
             '<svg viewBox="0 0 700 354" role="img" aria-labelledby="gain-title gain-desc">',
             '<title id="gain-title">Elo gains and 95 percent intervals</title>',
             '<desc id="gain-desc">The new evaluator scored higher at all three expansions for each training objective.</desc>']
    for v in range(0,126,25):
        parts.append(f'<path class="grid" d="M{x(v)} 36V278"/><text class="ticks" x="{x(v)}" y="308" text-anchor="middle">{v}</text>')
    for i, (j, b, _) in enumerate(gains):
        y = 76+82*i
        step = ("48k → 148k","148k → 298k","298k → 1M")[i]
        parts.append(f'<text x="160" y="{y+5}" class="ticks" text-anchor="end">{step}</text>')
        for record, color, h in ((j,"#e8c08a",y-15),(b,"#91d3ca",y+15)):
            lo, mid, hi = record["openbench_elo_lower_point_upper"]
            center = x(mid)
            point = (f'<circle class="point" cx="{center}" cy="{h}" r="6"/>' if record is j else
                     f'<path class="point" d="M{center} {h-7}l7 7-7 7-7-7z"/>')
            tip = f"{escape(record['dev'])} vs {escape(record['base'])} · {elo(record)}"
            parts.append(f'<g fill="{color}" tabindex="0" aria-label="{tip}"><title>{tip}</title>'
                         f'<path d="M{x(lo)} {h}H{x(hi)} M{x(lo)} {h-5}v10 M{x(hi)} {h-5}v10" stroke="{color}" stroke-width="2"/>'
                         f'{point}<text class="labels" x="{x(hi)+10}" y="{h+5}">{signed(mid,0)}</text></g>')
    parts.append('<text x="415" y="341" text-anchor="middle" class="ticks">Elo gained against the previous version</text></svg>'
                 '<figcaption>Each point shows a separate match. The line spans the 95% interval. Adding the three gains would assume that playing strength scales consistently across opponents.</figcaption></figure>')
    return "".join(parts)


def training():
    stats, gains = summarize()
    rows, returns = [], []
    for n, size, item in zip(GAMES, SIZES, stats):
        j, b = item["jepa"], item["baseline"]
        rows.append([f"{n:,}", f"{size:,}", f"{j['mae_pawns']:.4f}", f"{b['mae_pawns']:.4f}",
                     f"{j['sigmoid_mse']:.5f}", f"{b['sigmoid_mse']:.5f}"])
    for i, (j,b,interval) in enumerate(gains):
        diff = j["openbench_elo_lower_point_upper"][1] - b["openbench_elo_lower_point_upper"][1]
        label = "1M" if GAMES[i+1] == 1_000_000 else f"{GAMES[i+1]//1000}k"
        returns.append([f"{GAMES[i]//1000}k → {label}", elo(j), elo(b),
                        f"{signed(diff)} [{signed(interval[0])}, {signed(interval[1])}]"])
    def gain(k, start):
        return 100*(1-stats[-1][k]["mae_pawns"]/stats[start][k]["mae_pawns"])
    latest = gains[-1][:2]
    comparison = ("None of the three intervals for the difference in Elo gains excludes zero."
                  if all(lo<=0<=hi for _,_,(lo,hi) in gains) else "The last column compares the gains directly.")
    val = (table("Evaluator error on 106,199 held-out positions",
           ["Games","Positions","JEPA MAE","NNUE MAE","JEPA sigmoid MSE","NNUE sigmoid MSE"],rows)
           + f"""<div class="spread"><p>From 48,000 games to one million, the mean absolute error fell
           <strong>{gain('jepa',0):.1f}% for JEPA and {gain('baseline',0):.1f}% for the benchmark</strong>.
           </p><p>The final expansion alone reduced error by {gain('jepa',-2):.1f}% and
           {gain('baseline',-2):.1f}%, respectively. The experiment cannot tell us where the gains stop.</p></div>""")
    results = table("Change in playing strength over the previous training run · Elo and 95% intervals",
                    ["Training games","JEPA gain","NNUE gain","JEPA gain minus NNUE gain"], returns)
    wdl = [f"{r['wins']}–{r['draws']}–{r['losses']}" for r in latest]
    results += f"""<div class="spread"><p>In the last step, the million-game JEPA evaluator went {wdl[0]} against its
        predecessor. Benchmark NNUE went {wdl[1]}. Records are wins, draws and losses.</p><p>{comparison}
        The first two columns use OpenBench’s paired estimates. We resampled the same opening pairs
        for both models 20,000 times to compare their gains.</p></div>"""
    return chart(stats) + rating_chart(gains), val, results


def costs():
    rows = []
    for size, label in (("298k","298k"),("1m","1M")):
        cost = read(f"bench/forecast_cost_{size}.json")
        for depth in ("6","8"):
            sample = cost["depths"][depth]
            assert len(sample["trials"]) == 300
            s = sample["summary"]
            a, t = s["nodes"], s["wall_ns"]
            lo,hi = a["interval_pct"]
            rows.append([f"{label} · {depth} ply",f"{a['off']:,}",f"{a['on']:,}",
                         f"{signed(a['change_pct'],2)}% [{signed(lo,2)}, {signed(hi,2)}]",
                         f"{a['fewer']} / {a['more']}", s["moves_changed"],
                         f"{t['median_off']/1e6:.1f} → {t['median_on']/1e6:.1f}"])
    report = table("Does the forecast save search work? · Same 300 openings at each depth",
                   ["Training · depth","Nodes off","Nodes on","Change · 95% interval","Fewer / more boards","Move changes","Median ms off → on"], rows)
    evidence = [cost["depths"][depth]["summary"]["nodes"] for depth in ("6", "8")]
    finding = ("For the million-game model, enabling forecasts changed node counts by "
               f"{signed(evidence[0]['change_pct'],2)}% at depth six and "
               f"{signed(evidence[1]['change_pct'],2)}% at depth eight.")
    if all(item["interval_pct"][1] >= 0 for item in evidence):
        finding += " Neither depth shows a clear reduction in search work."
    return report + f"""<div class="reading"><p><strong>{finding}</strong> Nodes count visits during search, including tactical
        continuations. They exclude the forecast calculation itself. Node counts measure total work in the tree,
        so a change could reflect different cutoffs, re-searches or move order. We kept the network and search
        settings fixed, cleared the hash before every search and alternated the order. The intervals resample
        whole boards 5,000 times. Wall times include prediction and protocol overhead on a busy computer.
        <a href="{REPO}bench/forecast_cost.py">Test method</a> · <a href="{REPO}bench/forecast_cost_1m.json">Board results</a></p></div>"""


def quality(d):
    assert d["threshold"] == 10 and d["player_nodes"] == 8000
    assert d["positions"] == len(d["boards"]) and len(d["summary"]) == 4
    names = ["Training only", "Forecast only", "Full JEPAfish", "Forecast · deeper check"]
    rows = []
    for name, s in zip(names, d["summary"]):
        lo,hi = s["interval_cp"]
        assert s["changed"] == s["better"]+s["close"]+s["worse"]
        rows.append([name,f"{s['changed']:,}",s["better"],s["close"],s["worse"],
                     f"{signed(s['mean_cp'],2)} [{signed(lo,2)}, {signed(hi,2)}]"])
    t = table("Same positions and search budget · positive centipawns favor the change",
              ["Change","Different moves","Better","Under 10 cp apart","Worse","Mean gain · 95% interval"],rows)
    intervals = [s["interval_cp"] for s in d["summary"]]
    finding = ("All four intervals include zero. Stockfish 19 found no clear average gain or loss."
               if all(lo <= 0 <= hi for lo,hi in intervals)
               else "A positive mean gain indicates that Stockfish 19 preferred the new choices on average.")
    return f"""<div class="reading"><p><strong>{finding}</strong> When we enabled forecasts,
        JEPAfish changed its first move on {d["summary"][1]["changed"]:,} boards. The deeper check favored
        some of those changes and penalized others.</p>
        <p>We gave three players the same {d['positions']:,} positions from {d['source_games']:,} validation games,
        with 8,000 nodes per search. <strong>Training only</strong> compares the JEPA-trained evaluator
        with Benchmark NNUE, with live forecasts disabled. <strong>Forecast only</strong> switches the
        forecast on in the same JEPA-trained engine. <strong>Full JEPAfish</strong> compares the
        deployed engine with Benchmark NNUE.</p></div>{t}
        <div class="reading"><p>When moves differed, we forced Stockfish 19 to analyze each candidate separately with a
        fresh 60,000-node search. A gain of at least 10 cp counts as better, a loss of at least 10 cp
        as worse. Smaller differences go in the middle. The last row repeats the forecast comparison at
        240,000 nodes per choice. It uses the same decisions, so it provides a sensitivity check.</p>
        <p>The mean includes every board. Identical moves contribute zero. We use the difference in
        the judge’s scores for the mover, clipping each score to ±1,000 cp. This measures preference
        between the moves. Game ACPL instead measures loss relative to the judge’s own best move.
        The 95% intervals resample whole source games 5,000 times to keep related positions together.</p></div>
        <details><summary>Board selection and limitations</summary><p>We excluded the Arena opening
        sources and the separate 48-board sample. For each other game we sampled up to one position
        at plies 12–24, 25–60 and 61 onward. Each board had multiple legal moves and an annotation
        within three pawns of equality. We removed duplicate positions and started every search from
        its FEN. This sample shares the validation pool used to select checkpoints. Stockfish can be wrong,
        and the intervals cover sampling variation only. We did not adjust for multiple comparisons.</p>
        <p><a href="{REPO}bench/move_quality.py">Reproduce the test</a> ·
        <a href="{REPO}bench/move_quality.json">Every board, choice and judgment</a></p></details>"""


def studies(d):
    """Keep the displayed mover, SAN choices and judge deltas tied to the audited boards."""
    cases = [
        ("H1800", 15, "g8e7", "f7f6", "8...Ne7", "8...f6", 57),
        ("H1184", 28, "f4d6", "f4g5", "15.Bxd6", "15.Bg5", -61),
    ]
    panels = []
    assert d["summary"][-1]["nodes"] == 240000
    for name, ply, off, on, before, after, expected in cases:
        row, = (r for r in d["boards"] if r["source"] == name and r["ply"] == ply)
        side = "Black" if ply % 2 else "White"
        assert row["moves"][1:] == [off, on] and row["nodes"][1:] == [8000, 8000]
        first, second = (row["deep"][m]["cp"] for m in (off, on))
        gain = second - first
        assert gain == expected
        panels.append(f"""<a class="case-link" href="./?study={name}&amp;explain=1#explain">
            <span>{name} · {side} to move</span>
            <b>{before} → {after} <em>{signed(gain,0)} cp</em></b>
            <span>Stockfish 19 scored the first move at {signed(first,0)} cp and the second at
            {signed(second,0)} cp for {side}.</span><strong>Inspect this position ↗</strong></a>""")
    return '<div class="spread examples">' + "".join(panels) + '</div>'


def efficiency():
    """Compare like budgets. Each board has the same weight regardless of repeat count."""
    d = read("bench/efficiency.json")
    names = [BENCH, "JEPA training only", FISH]
    assert d["arms"] == names and d["threads"] == 1 and d["hash_mib"] == 16
    budgets = {"N8000": "8,000 nodes", "N60000": "60,000 nodes", "D6": "6 plies", "D8": "8 plies"}
    assert set(d["budgets"]) == set(budgets)
    observed = {}
    rows = []
    for key, label in budgets.items():
        item = d["budgets"][key]
        trials, stats = item["trials"], item["summary"]
        reps = 3 if key.startswith("N") else 1
        assert len(trials) == len({r["opening"] for r in trials}) == 300
        assert all(len(r["times_ns"]) == reps and len(r["nodes"]) == 3 and
                   all(len(t) == 3 and min(t) > 0 for t in r["times_ns"]) for r in trials)
        for i, name in enumerate(names):
            ns = sum(t[i] for r in trials for t in r["times_ns"]) / reps
            nodes = sum(r["nodes"][i] for r in trials)
            assert math.isclose(stats[name]["mean_ms"], ns/len(trials)/1e6)
            assert nodes == stats[name]["nodes"] and round(nodes*1e9/ns) == stats[name]["nps"]
        comparisons = []
        for a, b, comparison in [(0, 1, "training"), (1, 2, "forecast"), (0, 2, "full")]:
            point = stats[comparison]["ms_change_pct"]
            lo, hi = stats[comparison]["ci95_pct"]
            ratio = stats[names[b]]["mean_ms"] / stats[names[a]]["mean_ms"]
            assert math.isclose(point, 100*(ratio-1), abs_tol=1e-7) and lo <= hi
            if comparison != "training":
                comparisons.append(f"{signed(point,2)}% [{signed(lo,2)}, {signed(hi,2)}]")
        rows.append([label, *(f"{stats[name]['mean_ms']:.2f}" for name in names), *comparisons])
        observed[key] = stats

    def comparison(key, arm):
        stat = observed[key][arm]
        lo, hi = stat["ci95_pct"]
        return (f"{signed(stat['ms_change_pct'],2)}% "
                f"(95% interval {signed(lo,2)}% to {signed(hi,2)}%)")

    def assessment(keys):
        bounds = [observed[k]["forecast"]["ci95_pct"] for k in keys]
        if all(lo > 0 for lo, _ in bounds):
            if keys[0].startswith("N"):
                return ("The forecast runs once per candidate. At the larger budget, the same "
                        "root calculation takes up a smaller share of the search."
                        if observed[keys[0]]["forecast"]["ms_change_pct"] > observed[keys[1]]["forecast"]["ms_change_pct"]
                        else "Forecasting took longer at both node limits.")
            return "Forecasting took longer at both depths."
        if all(hi < 0 for _, hi in bounds):
            return "Forecasting saved time at both limits."
        if all(lo <= 0 <= hi for lo, hi in bounds):
            return "Both intervals include zero, leaving the direction uncertain."
        for key,(lo,hi) in zip(keys,bounds):
            if lo <= 0 <= hi:
                return f"The interval at {budgets[key]} includes zero, so the direction there is uncertain."
        return "The direction of the effect changed between the two limits."

    measurements = table("Mean wall time per search · relative changes with paired 95% intervals",
        ["Budget", "Benchmark (ms)", "Training only (ms)", "JEPAfish (ms)",
         "Forecast vs. training only", "JEPAfish vs. benchmark"], rows)
    throughput = observed["N60000"]
    return f"""<div class="spread"><p>With tournament play stopped, we timed one search at a time
        on 300 openings. All engines used one thread and an empty 16 MiB table for each position.
        We warmed up the processes, balanced the six possible running orders and measured
        from the UCI <code>go</code> command to <code>bestmove</code>.</p>
        <p><strong>Training only</strong> uses JEPAfish’s learned evaluator with the forecast
        predictors removed. The first percentage column isolates the cost of enabling forecasts.
        The last compares the complete engine with Benchmark NNUE.
        Negative percentages indicate faster searches.</p></div>
        {measurements}
        <div class="spread"><div><h4>Equal node budgets</h4>
        <p>Enabling forecasts changed the mean time by {comparison("N8000","forecast")} at 8,000 nodes
        and {comparison("N60000","forecast")} at 60,000 nodes.
        {assessment(("N8000","N60000"))}</p>
        <p>At 60,000 nodes, JEPAfish processed {throughput[FISH]["nps"]:,} nodes per second.
        The same evaluator without forecasts processed {throughput[names[1]]["nps"]:,}
        and Benchmark NNUE processed {throughput[BENCH]["nps"]:,}.</p></div>
        <div><h4>Equal search depths</h4>
        <p>At six and eight plies, forecasts changed the time by {comparison("D6","forecast")}
        and {comparison("D8","forecast")}, respectively. {assessment(("D6","D8"))}
        These timings include changes to the number of nodes visited.</p>
        <p>We averaged three repeats per board at each node budget and ran one search per
        board at each depth. We resampled whole boards 5,000 times, keeping all engines
        and repeats together.</p></div></div>
        <p class="resources"><a href="{REPO}bench/efficiency.py">Timing protocol</a>
        <a href="{REPO}bench/efficiency.json">All timings and node counts</a></p>"""


def static_blend():
    study = read("bench/isolate_blend.json")
    r, sha = study["results"], study["sha256"]
    assert r["games"] == 400 and r["tc"] == "N=8000" and not r["error"]
    assert len(study["pairs"]) == 200 and sha["dev"] == sha["base"]
    assert sha["dev_pred"] == sha["base_pred"]
    assert study["openings"] == read("bench/isolate_forecast.json")["openings"]
    assert sum(map(sum, study["pairs"])) == r["wins"] + r["draws"]/2
    assert study["referenceParity"] == len(study["trials"]) == 300
    assert min(study["verifiedStaticScores"]) > 0
    switches = sum(x["withBlend"]["bestmove"] != x["withoutBlend"]["bestmove"] for x in study["trials"])
    lo, mid, hi = r["openbench_elo_lower_point_upper"]
    finding = ("The blend improved playing strength in this test." if lo > 0 else
               "The neural value alone was stronger here." if hi < 0 else
               "The interval includes a tie, so the experiment leaves the strength benefit uncertain.")
    return f"""<h4 id="hybrid">Which parts of the hybrid help?</h4>
    <div class="spread">
      <div><p><strong>We switched off one rule.</strong> Both players used the million-game JEPAfish weights,
        the four concept readouts, live forecast scoring and the same alpha-beta search. One used the neural
        value alone at the leaves. The other averaged it with a score for material and piece placement.
        This isolates the score blend. The four named concepts remained supervised on both sides.</p>
        <p>With the blend, JEPAfish had <strong>{r['wins']} wins, {r['draws']} draws and {r['losses']} losses</strong>.
        It scored {(r['wins'] + r['draws']/2)/4:g}% for a difference of {signed(mid)} Elo
        (95% interval {signed(lo)} to {signed(hi)}). {finding}</p>
        <p>Each side searched 8,000 nodes per move on the same 200 paired openings as the other controls.
        The test binary reproduced every original search on 300 opening probes. Removing the rules
        changed {switches} of those first moves. We checked all {sum(study['verifiedStaticScores']):,}
        reported static scores against the assigned formula.
        <a href="{REPO}bench/blend.py">Procedure</a> ·
        <a href="{REPO}bench/isolate_blend.json">Results</a></p>
      </div>
      <div><p><strong>What a rule can do.</strong> A material count immediately registers the loss of a rook.
        A neural evaluator trained on human games may have few examples of the exact position.
        Averaging the two scores can limit a neural error. The same rule can undervalue a sound
        sacrifice. We did not classify games by the source of each error.</p>
        <p><strong>What search adds.</strong> A position can look promising in typical human continuations
        and still allow a forced checkmate. Alpha-beta can test that reply. An earlier
        <a href="{REPO}OPTIMIZATION.md">400-game search experiment</a> kept the weights fixed
        and scored 57.25% with the revised search. That tests particular search improvements.
        The sweeps against ChessJEPA and LeWM also change the weights, objectives and architectures.</p>
        <p><strong>Where JEPA helps most clearly.</strong> The predictor offers a testable estimate of how
        the position may change. Future concept estimates improved over simply repeating the current readings.
        The supervised engine also beat both external JEPA players. Those wins cannot establish that JEPA itself
        made the hybrid stronger.</p>
      </div>
    </div>"""


def interventions():
    audit = read("bench/v1_control.json")
    n = len(audit["positions"])
    assert n == 300 and audit["nodes"] == 8000
    changes = audit["changes"]
    examples = [r for r in audit["positions"] if r["release"]["move"] != r["identity"]["move"]]
    assert len(examples) == changes["move"]
    sample = next((r for r in examples if r["release"]["forecastBiasCp"] and
                   r["release"]["depth"] == r["identity"]["depth"]), examples[0])
    rows = []
    for key, name in [("training", "Add predictive training"), ("forecast", "Enable forecast scoring"), ("full", "Full JEPAfish vs. Benchmark NNUE")]:
        test = read(f"bench/isolate_{key}.json")
        r = test["results"]
        assert r["tc"] == "N=8000" and r["games"] == 400 and not r["error"]
        assert len(test["pairs"]) == 200
        points = r["wins"] + .5*r["draws"]
        assert sum(sum(pair) for pair in test["pairs"]) == points
        lo, _, hi = r["openbench_elo_lower_point_upper"]
        explanation = ("The interval includes an even result, so the effect on strength is uncertain."
                       if lo <= 0 <= hi else "The estimated interval excludes a tie under these conditions.")
        if key == "training":
            training_result = f"The JEPA-trained evaluator earned {points:g} of 400 points. {explanation}"
        elif key == "forecast":
            live_result = f"With live forecasts it earned {points:g} of 400 points. {explanation}"
        else:
            assert test["openings"] == read("bench/isolate_training.json")["openings"]
            full_result = f"The complete engine earned {points:g} of 400 points. {explanation}"
        rows.append([f'<a href="{REPO}bench/isolate_{key}.json">{name}</a>',
                     r["wins"],r["draws"],r["losses"],f"{(r['wins']+.5*r['draws'])/4:.2f}%",elo(r)])
    controls = table("Three comparisons · 400 OpenBench games each, larger score favors the change",
                     ["Change","Wins","Draws","Losses","Score","Elo difference · 95% interval"],rows)
    return f"""<div class="spread"><p><strong>Does the forecast change a decision?</strong> We searched 300 different openings
        at 8,000 nodes each. Replacing the learned forecast with a copy of the immediate position
        changed the first move on <strong>{changes['move']} boards ({100*changes['move']/n:.1f}%)</strong>,
        the score on {changes['score']} and the principal variation on {changes['pv']}.
        The copy produced the same moves, scores, depths, node counts and lines as disabling forecast scoring.
        The JEPA-trained evaluator stayed in place in all three searches.</p>
        <p class="numbers">For example, in {escape(sample['opening'])}, the engine chose
        <strong>{escape(sample['release']['san'])}</strong> with the forecast and
        <strong>{escape(sample['identity']['san'])}</strong> without it. The chosen move’s forecast
        adjustment was {signed(sample['release']['forecastBiasCp'],0)} cp from White’s perspective.
        <a href="{REPO}bench/v1_control.json">All three hundred positions</a></p></div>
        {controls}
        <div class="reading"><p>The first test compares predictive training with supervised training, using the same
        201,481-parameter evaluator architecture, positions, search and static scoring rules.
        Both turn off forecast scoring. {training_result}</p>
        <p>The second uses the same JEPA-trained evaluator on both sides
        and changes only the forecast adjustment. {live_result}</p>
        <p>The third test measures both JEPA changes directly against Benchmark NNUE at equal nodes.
        It keeps the score blend and search code fixed. {full_result} The direct clocked game results
        in Section 01 include the time spent on forecasts. These estimates use different budgets.</p>
        <p>Each test used the same 200 paired openings, 8,000
        nodes per move and a 16 MiB hash. The node cap allows extra clock time for prediction.
        These games are separate from the timed tournament. <a href="{REPO}bench/components.py">Reproduce the tests</a></p></div>"""


def competitors(rows, legs, baseline):
    names = (FISH,BENCH,"Smallbrain 7",GPT,"TinyPawn David","TinyPawn Goliath","ChessJEPA Difference","Stockfish 19")
    table_rows = []
    for name in names:
        r = rows[name]
        direct = "—" if name == FISH else f'<a href="{legs[name]["url"]}">{score(legs[name])}</a>'
        table_rows.append([name, f"{r['parameters']:,}", f"{r['weightMB']:.2f}", f"{r['mb']:.2f}",
                           f"{r['elo']:,}",f"{r['acpl']:.2f}",direct])
    competition = table("Selected engines · final column always shows JEPAfish wins, draws and losses",
                        ["Engine","Parameters","Weights MB","Total MB","Elo","Game ACPL","JEPAfish W–D–L"], table_rows)
    def s(name):
        return f"{legs[name]['scorePct']:g}%"
    rivals = f"""<div class="spread"><div><p>JEPAfish scored <strong>{s('Smallbrain 7')} against Smallbrain 7</strong>.
        That is the most direct check on what a similar parameter budget can achieve with a more
        conventional evaluator. Against <a href="https://github.com/Xtardy/tinypawn">TinyPawn</a>
        it scored <strong>{s('TinyPawn David')} against David</strong> and <strong>{s('TinyPawn Goliath')}
        against Goliath</strong>. Both use transformers that read the board as 64 square tokens.
        David has 2.20 times as many parameters as JEPAfish, but its quantized weights and
        executable together take just 1.19 MB. Goliath has 15.44 times as many parameters.
        Parameter count, download size and strength measure different things.</p>
        <h4>Another JEPA engine</h4>
        <p>JEPAfish scored <a href="{legs['ChessJEPA Difference']['url']}">{s('ChessJEPA Difference')}</a>
        against Antix5’s ChessJEPA Difference policy. Benchmark NNUE scored
        <a href="{baseline['ChessJEPA Difference']['url']}">{baseline['ChessJEPA Difference']['scorePct']:g}%</a>
        against it. These results apply to one policy and its tested weights. They cannot isolate
        the contribution of JEPA. We found no independent global rating ladder covering these JEPA
        engines under common conditions. See <a href="{REPO}JEPA_RIVALS.md">JEPA_RIVALS.md</a> for
        the other projects we considered.</p></div>
        <div><h4 id="chessdux">Predicting the next move with ChessDux</h4>
        <p><a href="https://huggingface.co/LLM-course/ChessDux/tree/ca92909e33ce0e4b73cc27b78c3ad2e97c3d1785">ChessDux by julesdamidaux</a>
        is a chess-specific GPT-style language model. It uses four causal attention layers, four heads per
        layer and 424,512 parameters, just 6.2% more than JEPAfish. Its input is the move history.
        For instance, the first move 1.e4 becomes <code>WP e2_f e4_t</code>. Our adapter plays the legal
        move with the highest joint probability of its tokens. It supplies legal moves, drops the oldest
        move pairs when the 384-token context fills, and never searches replies. This decoding choice can
        affect results. The model supplies no centipawn score. We leave search-only metrics blank.</p>
        <p><strong>JEPAfish scored {s(GPT)}</strong> in <a href="{legs[GPT]['url']}">100 games against ChessDux</a>.
        Benchmark NNUE scored <a href="{baseline[GPT]['url']}">{baseline[GPT]['scorePct']:g}%</a>.
        The comparison includes JEPAfish’s search advantage. It cannot isolate which learning objective
        is more effective. <a href="{REPO}bench/chessgpt/README.md">Adapter and numerical checks</a></p></div></div>"""
    return competition, rivals


def lewm():
    """Report the supplemental policy games separately from the rated round robin."""
    d = read("bench/lewm/result.json")
    assert d["opponent"] == "LeWM-Chess" and len(d["matches"]) == 2
    rows, books = [], []
    for player, m in zip((FISH, BENCH), d["matches"]):
        cfg = m["config"]
        assert cfg["dev_label"] == player + " (supplement)" and cfg["base_label"] == d["opponent"]
        assert m["games"] == 100 and cfg["movetime"] == 20 and not m["error"]
        book = [p["opening"] for p in m["openingPoints"]]
        assert len(book) == len(set(book)) == 50
        books.append(book)
        points = [v for pair in m["openingPoints"] for v in pair["points"]]
        assert len(points) == 100 and sum(points) / 100 == m["score"]
        record = [m[k] for k in ("wins", "draws", "losses")]
        assert record == [points.count(v) for v in (1, .5, 0)]
        times = [m["telemetry"][side]["meanWallMs"] for side in ("dev", "base")]
        rows.append([player, *record, f"{100*m['score']:g}%", *(f"{t:.2f}" for t in times)])
    assert books[0] == books[1]
    results = table("Supplemental OpenBench games · mean wall times per move include UCI communication",
                    ["Player", "Wins", "Draws", "Losses", "Score", "Player (ms)", "LeWM-Chess (ms)"], rows)
    finding = ("Both local engines won every game. These sweeps give no finite head-to-head Elo "
               "estimate and cannot distinguish the two winners."
               if all(m["wins"] == 100 for m in d["matches"])
               else "The rows below report each player’s results against the same policy.")
    return f"""<div class="spread">
        <p>We played <a href="./?games=lewm">200 additional games against LeWM-Chess</a>.
        Each local engine played the same 50 openings in both colors. <strong>{finding}</strong>
        These games are separate from the 18-engine standings.</p>
        <p>The <a href="{REPO}bench/lewm/README.md">LeWM-Chess v2 policy</a> reads a board image
        and scores legal moves in one forward pass. It uses 27,678,656 of the checkpoint’s
        50,861,761 parameters. Its latent predictor stays idle during play. This comparison
        measures complete systems, including the local engines’ search advantage.</p></div>
        {results}
        <p class="note">OpenBench requested 20 ms per move with no time forfeits. LeWM-Chess
        completed its full policy pass even when it exceeded that budget. Both matches ran
        concurrently on a shared computer.</p>
        <p class="resources"><a href="./?games=lewm">Replay the supplemental games ↗</a>
        <a href="{REPO}bench/lewm/result.json">Results and audit records</a>
        <a href="{REPO}bench/lewm/README.md">Policy details and PGNs</a></p>"""


def forecasts(meta):
    data = []
    for h in ("4","6","8"):
        m = meta["horizons"][h]
        latent = m["latent_mse"]
        mae = m["normalized_concept_mae"]
        data.append([h, f"{latent['gain_percent']:.1f}%",f"{mae['gain_percent']:.1f}%",
                     *(f"{m[c]['persistence']:.2f} → {m[c]['forecast']:.2f}"
                       for c in ("Material", "Space", "Activity", "King safety"))])
    return (table("Predicting future concepts · error from carrying today’s estimate forward → forecast error",
        ["Plies","Latent MSE drop","Concept MAE drop","Material","Space","Activity","King safety"],data)
        + f"""<div class="reading"><p>We tested all horizons on the same {meta['validation_positions']:,} starts.
        Each target comes from the later board in the recorded game. Material errors are in pawn units.
        The other errors are on 0–100 scales. The aggregate averages the two sides and normalizes
        each concept by its scale. Improving on an unchanged estimate at eight plies can be easier
        than at four because positions have had more time to change.
        <a href="{REPO}models/million-horizons.json">Detailed forecast errors</a></p></div>""")


def hardware(fish):
    return f"""<p>The packaged Windows engine used <strong>{fish['peakMiB']:.2f} MiB</strong> of peak
       working memory in an eight-position probe with a 16 MiB search table. A separate test of the
       earlier build with a 1 MiB starting table used about 10.1 MiB. Lowering the table limit after startup
       did not release the original allocation. Those numbers exclude the operating system and the Arena.</p>
       <p><strong>The smallest practical target we identified is a
       <a href="https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/">Raspberry Pi Zero 2 W</a></strong>
       with 512 MB RAM and a 1 GHz quad-core 64-bit Arm processor. Use a minimal 64-bit OS, Arm64 Node.js
       and the <a href="{REPO}engine/PLAY-JEPAFISH.md#run-without-a-gui">headless WebAssembly runner</a>.
       The Windows download needs x64 with AVX2 and FMA. In <a href="{REPO}bench/headless_measurements.json">three runs of the new weights</a> on
       Windows x64, the headless process peaked at 80.1–80.9 MiB including Node 25.9.
       The scripts, WebAssembly module and weights occupy 1.94 MB on disk before Node. This is a memory-based estimate.
       We have not tested the Pi, measured its move speed or established a minimum RAM requirement.</p>"""


def illustration(name, caption, target=None):
    source = ROOT / "paper" / name
    mime = "image/svg+xml" if name.endswith(".svg") else "image/png"
    url = "data:" + mime + ";base64," + b64encode(source.read_bytes()).decode()
    img = f'<img loading="lazy" style="display:block;width:100%;height:auto" src="{url}" alt="{escape(caption)}">'
    if target:
        img = f'<a href="./?{escape(target)}">{img}</a>'
    return f'<figure style="margin:16px auto 24px;max-width:1000px">{img}<figcaption>{escape(caption)}</figcaption></figure>'


def review_html(review, data):
    assert data["final"] and data["trainingGames"] == GAMES[-1] and data["counts"]["games"] == 15300
    rows = {r["name"]:r for r in data["rows"]}
    legs = {m["name"]:m for m in data["matches"]}
    baseline = {m["name"]:m for m in data["benchmarkMatches"]}
    assert len(rows) == 18 and len(legs) == 17 and len(baseline) == 16
    fish, bench = rows[FISH], rows[BENCH]
    curves, t, ret = training()
    decisions = read("bench/move_quality.json")
    competition, rivals = competitors(rows, legs, baseline)
    meta = read("models/million-horizons.json")
    assert meta["training_positions"] == 50759348
    horizons = data["horizons"]
    n = fish["moves"]
    assert n == sum(horizons.values())
    mix = ", ".join(f"{100*horizons[h]/n:.1f}% at {h} plies" for h in ("4","6","8"))
    values = dict(
        abstract=abstract(fish, bench, data["pairedField"], decisions), curves=curves,
        screen=illustration("arena.png", "Game 1 at ply 24. Open this position to compare the six-ply projection and the recorded search.", "test=264&game=1&ply=24&overview=1&view=projection"),
        mate=illustration("mate.png", "Black to move after 27.Rfc1. Open this position to play through the five-ply mate.", "test=274&game=22&ply=53&overview=1"),
        sizes=illustration("footprints.svg", "Small models by parameter count and deployed MB. Compression and numerical precision change how much space each weight occupies."),
        scorecards='<div class="pair">' + card(fish) + card(bench) + '</div>',
        direct=direct(legs[BENCH], data["pairedField"]), training=t, returns=ret,
        competition=competition, rivals=rivals, lewm=lewm(), hardware=hardware(fish),
        starts=f"{meta['training_positions']:,}", forecasts=forecasts(meta), deploy=f"{fish['mb']:.3f}",
        cost=costs(), quality=quality(decisions), intervention=interventions(), hybrid=static_blend(),
        studies=studies(decisions), efficiency=efficiency(),
        horizons=f"""<p>The forecast horizon is the distance to the prediction target. Search depth
          counts the plies in a completed search iteration. Across {n:,} JEPAfish decisions the forecast
          mix was {mix}. The average horizon was {fish['horizon']:.2f} plies. The engine ran
          {fish['forecasts']:.2f} candidate forecasts per decision on average. It applied a nonzero
          adjustment to {data['biasMoves']:,} chosen moves. Some would have won the search anyway.</p>""",
        search=f"""<p>In these games JEPAfish averaged <strong>{fish['depth']:.2f} completed plies</strong>,
          {fish['seldepth']:.2f} plies on the deepest line, {fish['nodes']:,.0f} nodes and {fish['ms']:.1f} ms
          per move. Overall throughput was {fish['nps']:,} nodes per second. Benchmark NNUE averaged
          {bench['depth']:.2f} completed plies and {bench['nps']:,} nodes per second.
          Wall times include the UCI exchange. Comparing these games alone mixes overhead with
          differences in position difficulty and machine load.</p>""")
    assert set(re.findall(r"{{(\w+)}}", review)) == set(values)
    rendered = re.sub(r"{{(\w+)}}", lambda m: values[m[1]], review)
    # Public games are relative to the installation on both localhost and GitHub Pages.
    return rendered.replace('href="' + SITE + '?', 'href="./?')
