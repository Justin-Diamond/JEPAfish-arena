"""Build offline OpenBench match comparisons from completed JEPAfish replay files.

With no arguments, build the full series. To preview finished matches only, run
python bench/horizon_viewer.py --ids 448 449 450
"""
import argparse
from base64 import b64encode
from html import escape
import json
import subprocess

if __package__:
    from .scale_viewer import PAGE, PIECES, ROOT, read_games
else:
    from scale_viewer import PAGE, PIECES, ROOT, read_games


RUNS = ROOT / "runs"
OUT = RUNS / "horizon/Matches.html"
IDS = tuple(range(448, 460))


def load_match(event):
    raw = json.loads((RUNS / f"match-{event}.json").read_bytes())
    result = raw.get("results")
    if not result or result["error"] or result["id"] != event or len(raw["pairs"]) * 2 != result["games"]:
        raise ValueError(f"OpenBench {event} has no complete result")
    config = raw["config"]
    if config["tc"] != config["base_tc"]:
        raise ValueError(f"OpenBench {event} uses asymmetric budgets")
    totals = {k: dict(moves=0, depth=0, nodes=0, uci_ms=0) for k in ("dev", "base")}
    pgns = []
    for n in range(1, result["games"] + 1):
        data = json.loads((RUNS / f"replays/{event}-{n}.json").read_bytes())
        first = (n - 1) % 2
        expected = (result["dev"], result["base"])[::1 if not first else -1]
        pgn = data["pgn"]
        if (data["testId"], data["gameNumber"]) != (event, n) or not all(
            f'[{color} "{name}"]' in pgn for color, name in zip(("White", "Black"), expected)
        ):
            raise ValueError(f"Wrong replay or color order in {event}/{n}")
        pgns.append(pgn)
        # Each frame includes the opponent's previous search. Count only the new one.
        for ply, frame in enumerate(data["frames"]):
            entry = frame["engines"][ply % 2]
            if entry.get("ply") != ply:
                continue
            total = totals["dev" if ply % 2 == first else "base"]
            total["moves"] += 1
            total["depth"] += entry["depth"]
            total["nodes"] += entry["nodes"]
            total["uci_ms"] += entry["timeMs"]
    for key, t in totals.items():
        for field in ("nodes", "uci_ms"):
            if t[field] != sum(pair[f"{key}_{field}"] for pair in raw["pairs"]):
                raise ValueError(f"{event} inconsistent {key} {field}")
        wall = sum(pair[f"{key}_wall_ns"] for pair in raw["pairs"]) / 1e6
        totals[key] = dict(depth=t["depth"]/t["moves"], nodes=t["nodes"]/t["moves"],
                           ms=t["uci_ms"]/t["moves"], wall=wall/t["moves"],
                           nps=t["nodes"]*1000/t["uci_ms"], moves=t["moves"])
    limit = f'{config["nodes"]:,} nodes' if config["nodes"] else f'{config["movetime"]} ms'
    match = dict(result, whiteFirst="dev", blackFirst="base", limit=limit, stats=totals)
    # Preserve the recorded PGN headers for checking color order. Use explicit
    # display names to distinguish the two classic models during replay.
    if 451 <= event <= 454:
        match["base"] = "Classic JEPAfish v1 · 1M"
    if 456 <= event <= 459:
        match["base"] = "Classic JEPAfish · 48k"
    games = read_games("\n\n".join(pgns), [match])[event]
    if any(games[i][1] != games[i+1][1] for i in range(0, len(games), 2)):
        raise ValueError(f"{event} mismatched openings")
    return match, games


STYLE = """
main{grid-template-columns:1fr}#series{padding-bottom:13px}#series th{padding:6px 7px}
#series td{padding:6px 7px}#series tbody tr{cursor:pointer}#series tbody tr:hover{background:#302a22}
#series tbody tr.active{background:#392e20;box-shadow:inset 3px 0 var(--tan)}
#series th:nth-child(2),#series td:nth-child(2){text-align:left}
#series button{padding:5px 9px;font-size:12px}#series tr.active button{color:#19140e;background:var(--tan)}
#series tr.group td{background:#191713;color:var(--tan);text-align:left;font-size:12px;font-weight:600;cursor:auto}
#series td b,#series td span{display:block}#series td span{color:var(--dim)}
#series .plus{color:#9bdebc}#series .minus{color:#ffb3a0}
#filter{flex:0 1 140px}#scope{font-size:12px}.notes{margin-top:7px}
@media(max-width:1150px){header,main,footer{width:96vw;max-width:100%}}
@media(max-width:700px){#series td,#series th{padding:4px 5px}#filter{flex-basis:90px}
#series th:first-child{position:sticky;left:0;background:#211e1a}#replay .controls{gap:4px}}
"""

HEADER = """
<header><div class="brand"><img src="data:image/png;base64,@LOGO@" alt=""><div>
<small>JEPAfish Arena · OpenBench</small><h1>Forecast &amp; evaluation matches</h1></div></div>
<div><b id="count"></b><p>Paired openings · Colors reversed in the second game</p></div></header>
<main><section id="series"><div class="row"><h2>Head-to-head results</h2><small>Choose a match to replay</small></div>
<div class="scroll"><table aria-label="OpenBench results in match order"><thead><tr><th>Replay</th><th>Engines</th>
<th>Limit / move</th><th>W · D · L</th><th>Score</th><th>Δ Elo</th><th>95% interval</th>
<th>Depth</th><th>Search ms</th><th>Wall ms</th><th>Nodes</th><th>Nodes / s</th>
</tr></thead><tbody id="matches"></tbody></table></div>
<p>The first engine gets one point per win and half per draw. Its Elo difference and 95% interval apply only to this opponent and budget. An interval spanning zero leaves the winner uncertain. A clean sweep has no finite Elo estimate.</p>
<details class="notes"><summary>How to read the experiments and timings</summary>
<p>JEPA 712 uses 712 activations across two board perspectives. Named 712 dedicates four units per side to material, space, activity and king safety. Formula 712 substitutes board calculations for those units at evaluation time.</p>
<p>CNN forecast 6.5 averages the move-ordering scores of two predictors trained six and seven plies ahead. Forecast off disables that ordering. Grid CNN 712 evaluates the board directly with a convolutional network blended with positional rules.</p>
<p>Search statistics follow the engine order shown. Depth, milliseconds and nodes are averages per searched move, excluding book moves. Search time comes from the engine. Wall time includes communication and scheduling under concurrent load. Nodes per second divide total nodes by total reported search time. Node-limited games may use different amounts of time.</p>
</details></section>
"""

COMPARE = r"""
let match,list,entry,white,black,moves,ply,names,flip=false;
const signed=x=>(x>0?'+':'')+x.toFixed(1);
const html=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const stack=(a,b)=>'<td><b>'+a+'</b><span>'+b+'</span></td>';
$('count').textContent=league.matches.length+' matches · '+fmt(Object.values(games).reduce((n,g)=>n+g.length,0))+' games';
const group=id=>id>=456?'Classic JEPAfish · 48,000 training games':id===455?'Formula substitution · fixed nodes':id>=451?'Released JEPAfish v1 · 1,000,000 training games':'Concept and forecast controls';
$('matches').innerHTML=league.matches.map((m,i)=>{
 const [lo,mid,hi]=m.openbench_elo_lower_point_upper||[], score=(m.wins+m.draws/2)*100/m.games;
 const rating=mid==null?'<td>—</td><td>—</td>':'<td class="'+(lo>0?'plus':hi<0?'minus':'')+'"><b>'+signed(mid)+'</b></td><td>'+signed(lo)+' … '+signed(hi)+'</td>';
 const stat=(k,n=0)=>stack(fmt(m.stats.dev[k],n),fmt(m.stats.base[k],n));
 const title=i&&group(league.matches[i-1].id)===group(m.id)?'':'<tr class="group"><td colspan="12">'+group(m.id)+'</td></tr>';
 return title+'<tr data-index="'+i+'"><th><button aria-label="Replay OpenBench '+m.id+'">#'+m.id+' ›</button></th>'+
 stack(html(m.dev),html(m.base))+'<td>'+html(m.limit)+'</td><td>'+[m.wins,m.draws,m.losses].join(' · ')+'</td><td><b>'+fmt(score,2)+'%</b></td>'+
 rating+
 stat('depth',2)+stat('ms',2)+stat('wall',2)+stat('nodes')+stat('nps')+'</tr>';
}).join('');
function outcome([n,_,r]){
 return r==='1/2-1/2'?'draws':(r==='1-0')===Boolean(n%2)?'wins':'losses';
}
function filterGames(n){
 const filter=$('filter').value;
 list=games[match.id].filter(g=>filter==='all'||outcome(g)===filter);
 $('game').replaceChildren(...list.map(([num,opening,result],i)=>new Option('Game '+num+' · '+opening+' · '+result,i)));
 load(Math.max(0,list.findIndex(g=>g[0]===n)));
}
function choose(i){
 match=league.matches[i];names={dev:html(match.dev),base:html(match.base)};
 document.querySelectorAll('#matches tr[data-index]').forEach((row,j)=>{
  row.classList.toggle('active',i===j);row.querySelector('button').setAttribute('aria-pressed',String(i===j));
 });
 $('pair').textContent=match.dev+' vs '+match.base;
 $('record').textContent=match.wins+' W　'+match.draws+' D　'+match.losses+' L';
 $('scope').textContent='Filter by '+match.dev+' result';
 $('filter').replaceChildren(...[['all','All games'],['wins','Wins'],['draws','Draws'],['losses','Losses']]
  .filter(([key])=>key==='all'||match[key]).map(([key,label])=>new Option(label+' ('+(match[key]||match.games)+')',key)));
 $('filter').value='all';filterGames(1);
}
$('matches').onclick=e=>{const row=e.target.closest('tr[data-index]');if(row){choose(Number(row.dataset.index));$('replay').scrollIntoView({block:'nearest'})}};
$('filter').onchange=()=>filterGames(entry[0]);
$('reverse').onclick=()=>{const n=entry[0];$('filter').value='all';filterGames(n%2?n+1:n-1)};
"""


def template():
    # Share the board, SAN move list, scrubber and keyboard navigation with Arena.
    prefix = PAGE[:PAGE.index("</style>")].replace("Round robin", "Forecast &amp; evaluation matches")
    board = PAGE[PAGE.index('<section id="replay">'):PAGE.index("const players=")]
    board = board.replace('<div class="controls"><button id="back"',
        '<div class="controls"><span id="scope" class="muted"></span>'
        '<select aria-label="Filter by result" id="filter"></select>'
        '<button id="reverse" title="Replay the opening with colors reversed">Paired game</button></div>'
        '<div class="controls"><button id="back"')
    replay = PAGE[PAGE.index("function load(i)"):PAGE.index("$('matrix').onclick")]
    replay = replay.replace("+' of '+list.length", "+' of '+match.games")
    controls = PAGE[PAGE.index("$('game').onchange"):PAGE.index("const first=league.matches[0]")]
    return prefix + STYLE + "</style>" + HEADER + board + COMPARE + replay + controls + "choose(0);</script></html>"


def build(ids=IDS, out=OUT):
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated match ID")
    matches, games = [], {}
    for event in ids:
        row, games[event] = load_match(event)
        matches.append(row)
        print(event, len(games[event]), row["dev"], "vs", row["base"], flush=True)
    modules = ROOT / "node_modules"
    def js(v):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<","\\u003c")
    assets = dict(
        LOGO=b64encode((ROOT / "public/jepafish.png").read_bytes()).decode(),
        PIECES=subprocess.check_output(["node", "--input-type=module", "-e", PIECES], cwd=ROOT, text=True),
        CHESS=(modules/"chess.js/dist/cjs/chess.js").read_text(encoding="utf8").split("//# sourceMappingURL")[0],
        LICENSES=escape("\n\n".join(k+"\n"+(modules/k/"LICENSE").read_text(encoding="utf8")
                                  for k in ("chess.js","react-chessboard"))),
        LEAGUE=js(dict(matches=matches)), GAMES=js(games))
    page = template()
    for key, value in assets.items():
        page = page.replace("@"+key+"@",value)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf8")
    print(out, out.stat().st_size, "bytes", len(matches), "matches", sum(map(len,games.values())), "games")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ids", type=int, nargs="+", default=IDS)
    build(cli.parse_args().ids)
