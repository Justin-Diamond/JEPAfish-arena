"""Render measured JEPAfish learning curves and independent OpenBench ladders."""
from pathlib import Path
import json
from curve import cubic_segments

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "public/study-data"
POINTS = range(50000, 1000001, 50000)


def plot(rows):
    x = lambda games: 56 + 660 * games / 1000000
    y = lambda v: 30 + 350 * (1.7-v)
    svg = ['<svg viewBox="0 0 754 285" role="img" aria-label="JEPAfish validation error in centipawns by number of games, measured on the same 106,199 positions." font-family="system-ui" font-size="12" fill="#4b4237">']
    for j in range(11,18):
        p = y(j/10)
        svg.append(f'<text x="43" y="{p+4}" text-anchor="end">{10*j}</text><path d="M56 {p}H716" stroke="#e3dcd1"/>')
    for n in range(0,1000001,100000):
        label = "1M" if n==1000000 else str(n//1000)+"k" if n else "0"
        svg.append(f'<text x="{x(n)}" y="258" text-anchor="middle">{label}</text>')
    svg.append('<text x="386" y="280" text-anchor="middle">Training games</text><text x="12" y="16">MAE · centipawns</text>')
    data = [r for r in rows if r["games"] < 1000000 or len(rows)==20]
    for metric, title, color, anchor in [("maePawns","Learned value","#9a5108",398),
                                           ("staticMaePawns","Blended evaluation","#256078",549)]:
        svg.append(f'<g fill="{color}"><text x="{anchor+23}" y="16">{title}</text>')
        dashed = 'stroke-dasharray="6 3"' if metric=="staticMaePawns" else ""
        svg.append(f'<path d="M{anchor} 12h18" stroke="{color}" stroke-width="2.5" {dashed}/>')
        if len(data) > 1:
            xs, ys = [x(r["games"]) for r in data], [y(r[metric]) for r in data]
            assert all(b-a==50000 for a,b in zip([r["games"] for r in data],[r["games"] for r in data][1:]))
            path = f'M{xs[0]} {ys[0]}'
            if len(xs)==2:
                path+=f'L{xs[1]} {ys[1]}'
            else:
                path+=''.join('C'+' '.join(f'{v:.2f}' for v in pts) for pts in cubic_segments(xs,ys))
            svg.append(f'<path fill="none" stroke="{color}" stroke-width="2.5" {dashed} d="{path}"/>')
        for row in rows:
            px,py=x(row["games"]),y(row[metric])
            mark = f'<circle cx="{px}" cy="{py}" r="4"/>' if not dashed else f'<path d="M{px} {py-5}l5 5 -5 5 -5 -5Z"/>'
            svg.append(f'<g stroke="white" stroke-width="1"><title>{row["games"]:,} games · {title} {row[metric]*100:.2f} cp</title>{mark}</g>')
        svg.append("</g>")
    return '<figure class="main-curve">' + "".join(svg) + '</svg></figure>'


def ratings(table, result, source):
    stages = {r["trainingGames"]:r for r in result["rows"]}
    records = []
    for size in [50000,500000,1000000]:
        row = stages.get(size, {})
        if row:
            assert row["sha256"] == source[size]["sha256"]
            assert row["predictorSha256"] == source[size]["predictorSha256"]
        matches = {m["level"]:m for m in row.get("matches",[])}
        wdl = []
        for level in result["levels"]:
            m = matches.get(level)
            score = f'{m["w"]}/{m["d"]}/{m["l"]}' if m else "—"
            wdl.append(f'<a href="./?games={m["id"]}">{score}</a>' if m and row.get("elo") else score)
        e = row.get("elo")
        elo = f'{e["estimate"]:,.0f} [{e["lo"]:,.0f}, {e["hi"]:,.0f}]' if e else "Pending"
        records.append([f'{size:,}', *wdl, f'{row.get("games",0):,}', elo])
    return table(["Training games","1,900","2,200","2,500","2,800","Games","Ladder Elo [95%]"],records)


def training_study(table, arena_elo, limited_elo):
    series = json.loads((WEB/"flagship-curve.json").read_bytes())
    measured = json.loads((WEB/"flagship-mae.json").read_bytes())
    ladder = json.loads((WEB/"flagship-ladder.json").read_bytes())
    assert series["validationHashes"] == measured["validationHashes"] and series["parameters"] == 197633
    rows = measured["points"]
    collected = {r["games"]:r for r in series["points"]}
    for r in rows:
        assert all(collected[r["games"]][k] == r[k] for k in ("maePawns","positions","sha256","predictorSha256"))
        assert abs(r["neuralMaePawns"]-r["maePawns"])<1e-4
    complete = measured["complete"]
    if complete:
        assert [r["games"] for r in rows] == list(POINTS)
    first,second,last = rows[0], rows[1], rows[-1]
    assert (first["games"],second["games"],last["games"]) == (50000,100000,1000000)
    gain = first["maePawns"] - last["maePawns"]
    lead = (first["maePawns"] - second["maePawns"])/gain
    mid = next((r for r in rows if r["games"]==500000),None)
    middle = f' From 500k to 1M the remaining gain was {100*(mid["maePawns"]-last["maePawns"]):.2f} cp.' if mid else ""
    if complete:
        best = min(rows, key=lambda r: r["maePawns"])
        assert min(rows, key=lambda r: r["staticMaePawns"]) == last
        middle += f' Learned error was lowest at {best["games"]//1000}k ({100*best["maePawns"]:.2f} cp), just {100*(last["maePawns"]-best["maePawns"]):.2f} cp below 1M. The blend was best at 1M.'
    report = f'{len(rows)} of 20 measured sizes. The isolated million-game point is the released model.' if not complete else 'Each marker is a trained checkpoint. Shape-preserving cubic segments connect neighboring observations.'
    cells = [[f'{r["games"]:,}',str(r["epoch"]),f'{100*r["maePawns"]:.2f}',f'{100*r["staticMaePawns"]:.2f}'] for r in rows]
    half = (len(cells)+1)//2
    grid = "".join(table(["Games","Epoch","Learned (cp)","Blended (cp)"],part) for part in [cells[:half],cells[half:]])
    diffs = [r for r in ladder["comparisons"] if r["base"]=="050k" and r["dev"]=="1m"]
    delta = diffs[0]["deltaElo"] if diffs else None
    trend = f' The million-game version gained {delta["estimate"]:+.0f} ladder Elo [{delta["lo"]:+.0f}, {delta["hi"]:+.0f}] over 50k.' if delta else ""
    if ladder["complete"]:
        gain2 = next(r["deltaElo"] for r in ladder["comparisons"] if r["dev"] == "1m" and r["base"] == "500k")
        rates = [sum(m["w"] + m["d"] * .5 for m in r["matches"]) * 100 / r["games"] for r in ladder["rows"]]
        trend = (f" Scores were {rates[0]:.2f}%, {rates[1]:.2f}% and {rates[2]:.3f}%. The overall gain was "
                 f'{delta["estimate"]:+.0f} Elo [{delta["lo"]:+.0f}, {delta["hi"]:+.0f}], including '
                 f'{gain2["estimate"]:+.0f} [{gain2["lo"]:+.0f}, {gain2["hi"]:+.0f}] from 500k to 1M.')
    return f"""<section class="start-page flagship-study" id="training">
<h2>6 · How much does JEPAfish gain from more games?</h2>
<p><b>From 50,000 games to one million, learned score error fell {100*gain/first["maePawns"]:.1f}%.</b> The first doubling to 100,000 games delivered {lead:.0%} of the total drop.{middle} Every model has 197,633 parameters, including its four-ply predictor.</p>
{plot(rows)}
<p class=caption><b>Figure 5.</b> {report} Mean absolute error (MAE) compares evaluations before search with Lichess annotations clipped to ±1,400 cp. Lower is better. Rules alone averaged {100*measured["classicalMaePawns"]:.2f} cp. A separate test measures move loss (ACPL). <a href="./study-data/flagship-mae.svg">Chart</a> · <a href="./study-data/flagship-mae.json">Measurements</a> · <a href="./study-data/flagship-curve.json">Checkpoint hashes</a></p>
<div class="methods curve-grid">{grid}</div>
<div class=prose><p>Each run starts from the same initialization and takes ten passes through a nested sample of complete games. Each sample adds 50,000 games from one seeded shuffle. The million-game point uses the released weights. The selected epoch minimizes sigmoid mean squared error on the same 106,199 positions from 2,000 validation games. Games stay intact across the training and validation split. The same validation set serves for model selection and error measurement.</p>
<p>The learned score fits annotations more closely. The blend won their direct match. Lower score error need not improve move ranking in search. Larger samples also mean more optimizer steps. This study holds parameter count fixed, without holding compute fixed.</p></div>
<h3>Independent Stockfish 19 calibration</h3>
{ratings(table,ladder,collected)}
<p class=caption>JEPAfish wins/draws/losses against four strength-limited Stockfish settings. Each set uses the same 50 openings in both colors, four concurrent games, 20 ms per move and a 16 MiB hash. All three use the live predictor. A logistic fit and 5,000 paired resamples estimate local ladder Elo and 95% intervals.{trend} This study reports the more conservative estimate of {arena_elo:,} Arena Elo. With a 20 ms move request, the separate 2,400 setting earned {limited_elo:,} here. The ladder fits nominal levels. Neither experiment measures longer-clock strength. <a href="./study-data/flagship-ladder.json">OpenBench results</a></p>
</section>"""

def chart_file(measured):
    """Self-contained, scalable export of the same points and axes as the paper."""
    rows = measured["points"]
    graphic = plot(rows).split("<svg ",1)[1].split("</svg>",1)[0]
    graphic = graphic.replace('viewBox="0 0 754 285"','x="18" y="100" width="754" height="285" viewBox="0 0 754 285"')
    desc = ("20 training sizes" if measured["complete"] else f'{len(rows)} of 20 training sizes measured')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1580" height="902" viewBox="0 0 790 451" font-family="system-ui, sans-serif">
<title>JEPAfish validation error by training set size</title>
<rect width="790" height="451" fill="white"/>
<text x="29" y="30" font-size="12" font-weight="700" fill="#90500b" letter-spacing="1.2">JEPAfish  /  TRAINING STUDY</text>
<text x="29" y="62" font-size="24" font-weight="650" fill="#241f19">How much does JEPAfish gain from more games?</text>
<text x="29" y="84" font-size="13" fill="#59554f">{desc} · 197,633 parameters · Same 106,199 validation positions</text>
<svg {graphic}</svg>
<path d="M29 397H761" stroke="#e3dcd1"/>
<text x="29" y="418" font-size="13" fill="#241f19">Lower is better. The blended evaluation averages the learned value with material and placement.</text>
<text x="29" y="437" font-size="12" fill="#59554f">Mean absolute error against Lichess annotations before search. Game ACPL is measured separately.</text>
</svg>"""
