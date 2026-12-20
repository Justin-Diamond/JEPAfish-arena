"""Render the compact model study. The final label requires a full audit and complete pilots."""
import argparse
from pathlib import Path
from html import escape
import json
import time
import flagship_architecture as architecture
import site_nav
import home_paper
from statistics import median
from study384_tables import table_field,table_opponents,write_csv,display,FISH
from study384_evidence import compact_rank
from flagship_figure import training_study, chart_file
from best_games import report_games

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"public"
OUTPUT=WEB/"JEPAfish-Study.html"
def read(name):
    path=ROOT/name
    return json.loads(path.read_bytes()) if path.is_file() else {}
def put(path,raw):
    tmp=path.with_suffix(".part")
    for i in range(25):
        try:
            tmp.write_text(raw,encoding="utf8",newline="\n")
            tmp.replace(path)
            return
        except PermissionError:
            if i==24:raise
            time.sleep(.2)
def table(headers,body):
    return ("<div class=scroll><table><thead><tr>"+"".join(f"<th>{x}</th>" for x in headers)+"</tr></thead><tbody>"+
            "".join("<tr>"+"".join(f"<td>{x}</td>" for x in row)+"</tr>" for row in body)+"</tbody></table></div>")
def replay(k,label):
    return f'<a href="./?games={int(k)}">{escape(label)}</a>'
def signed(n):
    return f"{n:+.1f}" if n is not None else "—"
def barred(pairs):
    maximum=max(v for _,v in pairs)
    return '<div class="bars">'+"".join(f'<div><span>{label}</span><i class="{"ours" if "JEPAfish" in label else ""}" style="width:{100*v/maximum:.2f}%"></i><strong>{v:,}</strong></div>' for label,v in pairs)+'</div>'
def leading(data):
    return max((r for r in data["rows"] if "JEPAfish" in r["name"] and r["elo"] is not None),key=lambda r:r["elo"])

def footprint(data):
    row=leading(data)
    sample=read("runs/single/flagship-memory.json")["models"].get(row["name"])
    if not sample:
        return "<p>The highest-ranked JEPAfish variant has no verified hardware probe yet.</p>"
    name=display(row["name"])
    assert round(sample["package_bytes"]/1e6,5)==row["arenaPackageMB"]
    assert round(row["engineBytes"]/1e6,5)==row["mb"]
    web = read("public/study-data/portable-memory.json")
    assert web["engine"] == name and web["parameters"] == row["parameters"]
    cache = read("public/study-data/flagship-cache.json")
    assert cache["engine"] == name and cache["sha256"] == sample["sha256"]
    assert cache["sameMoves"] == cache["sameWindows"] == cache["sameDepths"] == cache["positions"] == 8
    normal, late, compact = [r["memory"] for r in cache["probes"]]
    return f"""<h3>How small can JEPAfish run?</h3>
    <p>The <a href="https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Windows-x64.zip">1.02 MB ZIP</a> contains the {row["mb"]:.2f} MB engine file ({row["engineBytes"]:,} bytes), including both trained networks. The Arena loaded the same weights separately on one Haswell-class CPU thread without a GPU. The released engine reproduced all 82 test searches. The {web["withHostBytes"]:,}-byte portable build <a href="./study-data/portable-memory.json">peaked at {web["peakMiB"]:.2f} MiB with Node.js</a> and matched the native moves, depths and forecast windows.</p>
    <p><b>The search cache accounts for most of the native footprint.</b> With the standard 16 MiB cache, the median peak was {normal["medianPeakMiB"]:.2f} MiB. Changing to 1 MiB after startup still peaked at {late["medianPeakMiB"]:.2f} MiB. Allocating 1 MiB from startup cut that to <b>{compact["medianPeakMiB"]:.2f} MiB</b> (range {compact["rangeMiB"][0]:.2f}–{compact["rangeMiB"][1]:.2f}). Across <a href="./study-data/flagship-cache.json">five launches per setting</a>, all eight 8,000-node searches kept the same move, depth and window. Playing strength at 1 MiB remains untested.</p>
    <p>These process peaks exclude the operating system and Arena. The <a href="https://wiki.friendlyelec.com/wiki/index.php/NanoPi_NEO2">40 × 40 mm NanoPi NEO2</a> could host the portable engine under <a href="https://armbian.com/boards/nanopineo2">Linux</a> with ARM64 vector instructions. The <a href="https://docs.m5stack.com/en/core/Stamp-P4">29.8 × 22 mm Stamp-P4</a> has a <a href="https://documentation.espressif.com/esp32-p4_datasheet_en.pdf">10 × 10 mm chip with 32 MB of memory</a> and needs a RISC-V port. Neither board has been tested. The hardware minimum is unknown.</p>"""


def diagram():
    roles = {"learn": "Direct JEPA", "influenced": "Hybrid system (JEPA-trained or JEPA-guided)", "rules": "Standard engine logic"}
    paths = [
        ("1 · Training", [
            ("learn", "Board encoding", "Mask about 12%"),
            ("learn", "JEPA predictor", "Forecast 384 features"),
            ("learn", "Forecast error", "Target at +4 plies"),
            ("influenced", "JEPA-trained NNUE", "+ trained predictor")]),
        ("2 · Live JEPA", [
            ("influenced", "Root encoding", "JEPA-trained NNUE"),
            ("learn", "JEPA predictor", "Forecast four plies"),
            ("learn", "Expected change", "Mean squared difference"),
            ("influenced", "JEPA-guided window", "±20, ±40 or ±60 cp")]),
        ("Static evaluation", [
            ("influenced", "JEPA-trained NNUE", "Neural position score"),
            ("rules", "Classical score", "Material and placement"),
            ("rules", "Equal weighting", "Average in centipawns"),
            ("rules", "Static score", "From the mover’s side")]),
        ("Move selection", [
            ("rules", "Generate moves", "Use chess rules"),
            ("influenced", "Alpha-beta pruning", "JEPA-guided window"),
            ("rules", "Retry at full bounds", "If the window fails"),
            ("rules", "Choose move", "Last completed depth")])]
    alt = ("JEPA helps train the NNUE in step 1 and guides the initial alpha-beta window in step 2. "
           "The engine averages the neural and classical scores. Alpha-beta makes the cutoffs.")
    s = f'<figure><div class="diagram" aria-label="{alt}"><span class="diagram-key">'
    for role, label in roles.items():
        s += f'<span class="{role}">{label}</span>'
    s += '</span>'
    for name, steps in paths:
        s += f"<strong>{name}</strong>"
        for i, (role, title, desc) in enumerate(steps):
            if i:
                connector = "+" if name == "Static evaluation" and i == 1 else "→"
                s += f'<i>{connector}</i>'
            s += f'<div class="{role}"><b>{title}</b>{desc}</div>'
    return s + """</div><figcaption><b>Figure 1. Where JEPA contributes.</b> Blue marks the hybrid components. In step 1, forecast errors, position scores and explicit heuristics train the NNUE. In step 2, predicted change guides the initial search window from depth four. Alpha-beta applies its own cutoff rules. The forecast adds no points or plies.</figcaption></figure>"""

def mechanism():
    return """<section class="mechanism"><h2>Two roles for prediction</h2><div class="methods">
    <div><h3>1 · Learn what to notice</h3><p>The current board is the <b>context view</b>. The board four plies later in the same game is the <b>target view</b>. From the partially masked context encoding, JEPA predicts the 384 features of the target encoding. Prediction errors update both the predictor and the encoder of the JEPA-trained NNUE.</p></div>
    <div><h3>2 · Decide where to start the search</h3><p>Once per turn, the predictor estimates how much the representation will change. From depth four, small changes suggest a narrow range around the previous score. Large changes widen it. Alpha-beta searches legal replies and chooses the move. Scores are in centipawns (cp), with 100 cp per pawn.</p></div>
    </div></section>"""
def attribution():
    trained=read("runs/single/controls384_four.json")["boards"]
    live=read("runs/super384/quality.json")["boards"]
    assert len(trained)==len(live)==500
    rows=[]
    for title,a,b,field in [
        ("Training · Tiny pair, full window",[r["players"]["million384"] for r in trained],
         [r["players"]["benchmark384"] for r in trained],"blend_cp"),
        ("Play · live vs fixed window",[r["players"]["super"] for r in live],
         [r["players"]["fixed"] for r in live],"blendCp")]:
        assert all(x[field][1]==y[field][1] for x,y in zip(a,b))
        delta=[abs(x[field][2]-y[field][2]) for x,y in zip(a,b)]
        neural=sum(x[field][0]!=y[field][0] for x,y in zip(a,b))
        moves=sum(x["move"]!=y["move"] for x,y in zip(a,b))
        rows.append([title,neural,sum(d!=0 for d in delta),f"{median(delta):.0f} cp",moves])
    stats=read("runs/super384/training-work.json")["stats"]
    rows.insert(1,["Training · both at ±40 cp",*rows[0][1:-1],stats["training"]["moves"]])
    for r,t in zip(trained,live,strict=True):
        assert r["fen"]==t["fen"]
        assert r["players"]["million384"]["blend_cp"]==t["players"]["super"]["blendCp"]==t["players"]["fixed"]["blendCp"]
    return """<h3>Does JEPA change the evaluation?</h3>"""+table(
        ["Comparison on 500 boards","Neural scores changed","Static scores changed","Median |Δ static|","Moves changed"],rows)+"""
        <p class=caption>With both windows fixed at ±40 cp, predictive training changed 150 moves. Stockfish judged 71 better, 70 worse and nine tied. The change in mean loss was +0.24 cp [−4.84, +5.45].</p>
        <p><b>Breaking a pin.</b> Against Lc0, JEPAfish played <a href="./?test=654&amp;game=6&amp;ply=17">9…g5!</a> Searchless and Oracle both chose 9…Nxe4, losing the queen to 10.Bxd8. After 9…g5! 10.fxg5, White’s own pawn blocks the bishop’s path to d8. Now 10…Nxe4 works. In a <a href="./study-data/lc0-replay.json">fixed-window replay</a> at 9,068 nodes the JEPA-trained engine found …g5 at depth five. The supervised control castled and only found …g5 at 12,235 nodes. The live forecast chose the same ±40 cp window. This example comes from a review of completed games. It cannot establish the average effect.</p>"""

def search(data):
    c=read("runs/super384/confirmation.json")
    trials=[]
    for key,label in (("nodes","8,000 nodes"),("time","20 ms")):
        if key not in c.get("results",{}):continue
        r=c["results"][key]["combined"]
        lo,hi=r["scorePct95"]
        a,b=r["devStats"],r["baseStats"]
        trials.append([label,r["games"],f'{r["wins"]}/{r["draws"]}/{r["losses"]}',f'{r["scorePct"]:.1f}% [{lo:.1f}, {hi:.1f}]',
                       *[f'{a[k]:.3f} / {b[k]:.3f}' for k in ("retries","depth","ms")]])
    return table(["Budget","Games","JEPAfish W/D/L","JEPAfish score [95%]","Retries / move","Depth","Wall ms / move"],trials)
def report(data,final):
    index = (ROOT / "index.html").read_text(encoding="utf8")
    start = index.index('<footer class="author-footer"')
    contact = index[start:index.index("</footer>", start)+9]
    contact = contact.replace("X · @justindiamondhq", "X Account")
    rows = {r["name"]: r for r in data["rows"]}
    size_chart = [(display(key), rows[key]["parameters"]) for key in (
        "JEPAfish 384 (1M)", FISH, "Classic Benchmark NNUE",
        "Smallbrain 7", "ChessDux", "TinyPawn David",
    )]
    interaction = read("public/study-data/concept-interaction.json")
    assert interaction["full"]["engines"] == len(rows)
    omitted = next(item for item in interaction["sensitivity"] if set(item["omitted"]) == {"RubiChess 20240817","Weiss 2"})
    fish=next(r for r in data["rows"] if r["name"]==FISH)
    c=data["counts"]
    gap=data["poolGaps"].get("superVsRegularBenchmark")
    pool=(f'{"Final" if final else "Provisional"} · {c["pairings"]} of {c["expectedPairings"]} pairings. JEPAfish ranked {fish["rank"]} of {len(data["rows"])} at {fish["elo"]:,} local Elo ({fish["w"]:,} wins, {fish["d"]:,} draws, {fish["l"]:,} losses). Its estimated difference from NNUE Benchmark was {signed(gap["delta"])} Elo (95% confidence interval (CI) {signed(gap["lo"])} to {signed(gap["hi"])}).' if gap else
          f'The round robin has completed {c["pairings"]} of {c["expectedPairings"]} pairings.')
    complete = read("public/study-data/flagship-mae.json").get("complete") and read("public/study-data/flagship-ladder.json").get("complete")
    status=("Final results" if complete else "Final tournament · Training study in progress") if final else "Interim results · testing in progress"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="author" content="Justin Diamond"><title>JEPAfish · Predictive learning for chess evaluation and search</title>
<meta property="og:type" content="article">
<meta property="og:title" content="JEPAfish · Predictive learning for chess evaluation and search">
<meta property="og:description" content="How a 197,633-parameter chess engine uses JEPA to train its evaluator and guide alpha-beta search.">
<meta property="og:image" content="https://jepafish.com/logos/jepafish-share.png?v=7">
<meta property="og:image:width" content="1280"><meta property="og:image:height" content="640">
<meta property="og:image:alt" content="JEPAfish, 2,414 Arena Elo. 59 wins, 17 draws and 24 losses against Stockfish 19 at its 2,400 setting.">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:creator" content="@justindiamondhq">
<meta name="twitter:image" content="https://jepafish.com/logos/jepafish-share.png?v=7">
<link rel="icon" href="./jepafish.png"><link rel="stylesheet" href="./study384.css"><link rel="stylesheet" href="./contact.css">
<link rel="stylesheet" href="./site-nav.css">
{site_nav.navigation(final=final)}
<main><header><img src="./jepafish-paper.png" alt=""><h1>JEPA<em>fish</em><br><span>Predictive learning for chess evaluation and search</span></h1>
{architecture.BYLINE}
<p class="edition">JEPAfish v0.1.0 · {status} · December 20, 2026</p></header>
{compact_rank(data,fish)}
{home_paper.abstract(fish, len(rows), c["games"])}
{mechanism()}
{diagram()}
<div class="paper-links"><a href="./?play=1">Play JEPAfish</a><a href="#features">Feature maps</a><a href="./?games=best">Best Games</a><a href="{architecture.REPO}">JEPAfish source code</a><a href="{architecture.REPO}-arena">JEPAfish Arena code</a></div>
{architecture.training()}
{architecture.evaluation()}
{architecture.search_path(fish)}
{home_paper.walkthrough()}
{architecture.choices(table,data,interaction,omitted)}
{architecture.effects(attribution(),search(data),data["poolGaps"])}
{architecture.replay_effects()}
{architecture.representation_checks()}
{training_study(table,fish["elo"],rows["Stockfish 19 (2400)"]["elo"])}
{architecture.size(table,barred(size_chart),footprint(data),rows)}
{architecture.discussion()}
{architecture.references()}
<section class="full standings"><h2>Appendix A · Arena standings</h2>
<p>{pool} NPS measures nodes per second.</p><div class=scroll>{table_field(data)}</div>
{architecture.arena_details(data,rows,omitted)}</section>
<section class=full><h2>Appendix B · JEPAfish against each opponent</h2>
<p class=caption>Paired metrics list JEPAfish first. ΔElo is the direct match estimate. Choose any opponent to inspect the games. The {fish["games"]:,} games in this table are part of the round robin.</p>
<div class=scroll>{table_opponents(data).replace("href='?games=","href='./?games=")}</div>
<h3>Reading the match scores</h3>
<p>A win earns one point and a draw earns half a point. JEPAfish scored 3.5% against Arasan 26.1 with one win, five draws and 94 losses. Its only win, <a href="./?test=634&amp;game=37&amp;ply=28">game 37</a>, opens the collection on the next page. The two pinned pawns explain why 15.Qg6!! works.</p>
<p>Against Berserk 14, JEPAfish scored 5% with three wins and four draws. In <a href="./?test=635&amp;game=87&amp;ply=82">game 87</a>, the static evaluation put White 1.24 pawns behind before 42.Nh4+. Searching ten plies gave White a 4.83-pawn advantage. At depth 24, Stockfish 19 scored 42.Nh4+ at +8.41 and its next choice at 0.00.</p>
<p>Stockfish 19 at its 2,400 setting earned {rows["Stockfish 19 (2400)"]["elo"]:,} local Elo. JEPAfish scored 67.5% against that setting. Unrestricted Stockfish 19 won all 100 games.</p></section>
{report_games()}
</main>{contact}</html>"""
def build(final=False):
    data=read("public/arena384/field.json")
    pilots=read("public/arena384/profiles.json")
    rated={m["id"] for m in data["matches"]}
    pilots["matches"]=[m for m in pilots["matches"] if m["id"] not in rated and "Stockfish 16" not in (m["dev"],m["base"])]
    for m in pilots["matches"]:
        for side in ("dev","base"):
            if m[side]=="JEPAfish":m[side]="JEPAfish 384 (1M)"
            if m[side]=="Benchmark NNUE":m[side]="Classic Benchmark NNUE"
    if final:
        assert leading(data)["name"] in read("runs/single/flagship-memory.json")["models"]
        assert read("runs/super384/rules-panel.json")
        n = len(data["rows"])
        names = {r["name"] for r in data["rows"]}
        assert "Stockfish 16" not in names and "Stockfish 19" in names
        assert n == 26 + int("Stockfish 19 (2400)" in names)
        assert data["dashboardComplete"] and data["counts"]["games"]==50*n*(n-1)
        assert len({m["id"] for m in data["matches"]})==n*(n-1)//2
        assert all(r["games"]==100*(n-1) and r["acplComplete"] for r in data["rows"])
        assert read("runs/super384/confirmation.json")["complete"]
        assert read("runs/grid384/results.json")["final"] and read("runs/single/grid384_quality.json")
        assert {650,656,664,675} <= {m["id"] for m in pilots["matches"] if m["dev"]=="Super Blind JEPAfish"}
        for name in names:
            assert sum(name in (m["dev"],m["base"]) for m in data["matches"])==n-1
        frozen=read("public/arena384/legacy.json")
        active={r["name"] for r in data["rows"]}
        assert not active.intersection({"Super Benchmark NNUE","Classic JEPAfish","JEPAfish Large"})
        assert active.intersection(r["name"] for r in frozen["rows"])=={"Classic Benchmark NNUE"}
        assert rated.intersection(m["id"] for m in frozen["matches"])=={m["id"] for m in frozen["matches"] if {m["dev"],m["base"]}<=active}
        assert len({frozenset((m["dev"],m["base"])) for m in data["matches"]})==n*(n-1)//2
        assert {808,812,816,819,827}<={m["id"] for m in pilots["matches"]}
        assert read("runs/super384/oracle-quality.json") and read("runs/single/large_quality.json")
        assert {"Oracle Benchmark NNUE","Benchmark NNUE Large"}<={r["base"] for r in pilots["matches"]}
    out=WEB/"study-data"
    write_csv(data,out)
    put(out/"conv-pilot.md",(ROOT/"bench/conv-pilot.md").read_text(encoding="utf8"))
    export=dict(matches=[{**m,"dev":display(m["dev"]),"base":display(m["base"])} for m in pilots["matches"]],
                states={display(k):v for k,v in pilots.get("states",{}).items()})
    put(out/"trials.json",json.dumps(export,ensure_ascii=False,indent=2))
    put(out/"flagship-mae.svg", chart_file(read("public/study-data/flagship-mae.json")))
    put(OUTPUT,report(data,final))
    print(OUTPUT,data["counts"]["games"],len(pilots["matches"]),"final",final,flush=True)
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--final",action="store_true")
    args=cli.parse_args()
    build(args.final)
