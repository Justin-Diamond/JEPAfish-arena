"""Build the standalone JEPAfish Arena round-robin viewer from league.json and league.pgn."""
from base64 import b64encode
from html import escape
import json
import re
import subprocess

if __package__:
    from .first_explorer import ROOT, PIECES
else:
    from first_explorer import ROOT, PIECES

WORK = ROOT / "runs/scale"
OUT = WORK / "RoundRobin.html"


def read_games(pgn, matches):
    groups = {int(m["id"]): {} for m in matches}
    for block in re.split(r'(?m)(?=^\[Event ")', pgn):
        if not block.strip():
            continue
        headers, text = block.split("\n\n", 1)
        h = dict(re.findall(r'^\[(\w+) "(.*)"\]$', headers, re.M))
        event = int(h["Event"].split()[-1])
        if event not in groups:
            continue
        number = int(h["Round"])
        if number in groups[event]:
            raise ValueError(f"Duplicate game {event}/{number}")
        result = h["Result"]
        # Preserve the recorded telemetry per ply without carrying duplicate
        # headers or full HTML per position. Chess.js replays one game at a time.
        moves, info = [], []
        for token in re.findall(r"\{[^}]*\}|[^\s{}]+", text):
            if token.startswith("{"):
                info[-1] = token[1:-1].replace(", n=", " · ").replace(", sd=", " · ")
            elif token != result and not re.fullmatch(r"\d+\.+", token):
                moves.append(token)
                info.append("")
        if not moves or result not in {"1-0","0-1","1/2-1/2"}:
            raise ValueError(f"Incomplete game {event}/{number}")
        groups[event][number] = [number, h.get("Opening", ""), result, h.get("Termination", ""), moves, info]
    result = {}
    for m in matches:
        event = int(m["id"])
        rows = [g for _, g in sorted(groups[event].items())]
        counts = [0,0,0]
        for number, _, score, *_ in rows:
            counts[1 if score=="1/2-1/2" else 0 if (score=="1-0")==bool(number%2) else 2] += 1
        expected = [m[k] for k in ("wins","draws","losses")]
        if counts != expected:
            raise ValueError(f"OpenBench {event} PGNs {counts} differ from match totals {expected}")
        result[event] = rows
    return result


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>JEPAfish Arena · Round robin</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#141311;color:#fff8ec;font:14px/1.45 'Segoe UI',Arial,sans-serif;font-variant-numeric:tabular-nums;--tan:#f3c785;--dim:#c2b9aa;--line:#443c31}
header,main,footer{width:min(1280px,96vw);margin:auto}header,.row,.controls,.brand{display:flex;align-items:center;gap:10px}header,.row{justify-content:space-between}
header{padding:16px 0;flex-wrap:wrap}.brand img{width:52px}h1,h2,p{margin:0}h1{font-size:23px;line-height:1.2;letter-spacing:-.6px}h2{font-size:17px}
small{font-size:11px;text-transform:uppercase;letter-spacing:1.1px;font-weight:650;color:var(--tan)}
button,select{background:#302a23;color:inherit;border:1px solid #55493b;border-radius:6px;font:inherit;font-weight:600;padding:7px 10px;cursor:pointer}
button:hover,select:hover{border-color:var(--tan)}button:disabled{opacity:.5;cursor:default}:focus-visible{outline:2px solid #80cdd0}
main{display:grid;grid-template-columns:1.4fr 1fr;gap:12px}
section{background:#201d19;border:1px solid #3c342d;padding:16px;border-radius:12px;min-width:0}
p,footer,.muted{color:var(--dim);font-size:13px}.scroll{overflow:auto}
table{border-collapse:collapse;width:100%;text-align:right;margin:8px 0;font-size:13px;white-space:nowrap}
td,th{padding:7px 5px;border-bottom:1px solid var(--line)}th:first-child{text-align:left}th{font-weight:600}
thead{font-size:11px;color:var(--dim)}.gold,#rank tr:first-child,#record{color:var(--tan)}
#rank td:nth-child(3){font-weight:bold}.matrix td,.matrix th{padding:2px 3px;text-align:center;border:none}.matrix th:first-child{text-align:left}
.matrix button{width:100%;min-width:37px;padding:5px 2px;font-size:12px;border-color:transparent}
.matrix .up{background:#3b5245;color:#d8efda}.matrix .down{background:#513832;color:#f7cac0}
.matrix button:hover,.matrix .active{box-shadow:inset 0 0 0 2px var(--tan)}.matrix .active{color:#17110b;background:var(--tan)}
#replay{grid-column:1/-1;display:grid;grid-template-columns:minmax(270px,430px) 1fr;gap:22px}
#board{display:grid;grid-template-columns:repeat(8,1fr);border-radius:5px;overflow:hidden}
.cell{display:grid;place-items:center;background:#efdcbb;aspect-ratio:1;position:relative}.dark{background:#966e4f}.last:before{content:"";position:absolute;inset:0;background:#f6be39bc}
.cell svg{width:95%;height:95%;position:absolute}.cell i{position:absolute;top:0;left:3px;color:#654828;font:600 10px Arial}.dark i{color:#fff0d8}
#replay>div{min-width:0}.player{padding:6px 0}.player span{font-size:12px;color:var(--dim)}
.controls{gap:6px;margin-top:12px}select,input{min-width:0;flex:1}input{accent-color:var(--tan)}#record{font-weight:650}
#moves{margin-top:10px;background:#181613;border:1px solid var(--line);padding:10px;border-radius:6px;height:207px;overflow:auto;line-height:2.05}
#moves button{padding:3px 5px;border:0;background:transparent;font-weight:500}#moves button:hover{color:var(--tan)}#moves button.active{background:var(--tan);color:#201912}
#moves span{color:#ad9d86;margin-left:6px;font-size:12px}.result{font-weight:650}.hint{margin-top:10px}
#readout{padding:9px 12px;border-left:3px solid var(--tan);background:#322b22;margin-top:10px;font-size:13px}
footer{padding:14px 0 28px}summary{cursor:pointer;color:var(--tan)}pre{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:1150px){main{grid-template-columns:1fr}header,main,footer{max-width:900px}#replay{grid-template-columns:42% 1fr;gap:14px}}
@media(max-width:700px){header,main,footer{max-width:550px}#replay{display:flex;flex-direction:column-reverse}#replay>div:first-child{max-width:420px;width:100%;align-self:center}#moves{height:90px}body,table{font-size:12px}.row{flex-wrap:wrap;gap:5px}section{padding:11px}.matrix td,.matrix th{padding:2px 1px}.matrix button{min-width:30px;font-size:11px}button,select{padding:6px}h1{font-size:20px}}
</style>
<header><div class="brand"><img src="data:image/png;base64,@LOGO@" alt=""><div><small>JEPAfish Arena · Research</small><h1>Round robin</h1></div></div>
<div><b id="count"></b><p>20 ms per move · Colors reversed on paired openings</p></div></header>
<main><section><div class="row"><h2>Standings</h2><small>Relative Elo</small></div>
<div class="scroll"><table><thead><tr><th>Engine</th><th>W · D · L</th><th>Points</th><th>Elo</th><th>95% interval</th><th>Depth</th><th>ms</th><th>Nodes</th><th>Params</th></tr></thead><tbody id="rank"></tbody></table></div>
<p>@RATING@ Depth, elapsed time and nodes are averages per move. Width counts activations across both perspectives.</p></section>
<section><div class="row"><h2>Head to head</h2><small>Points per 100 games</small></div>
<div class="scroll"><table class="matrix" aria-label="Points scored by row against column" id="matrix"></table></div>
<p>Read across a row. Select a score to replay that pairing. Each win earns one point and each draw earns half.</p></section>
<section id="replay"><div><div class="row player" id="top"></div><div id="board"></div><div class="row player" id="bottom"></div></div>
<div><div class="row"><h2 id="pair"></h2><div id="record"></div></div>
<div class="controls"><button id="back" aria-label="Previous game">←</button><select id="game" aria-label="Choose game"></select><button id="forward" aria-label="Next game">→</button></div>
<div class="row hint"><small id="event"></small><span class="result" id="result"></span></div>
<div id="moves" aria-label="Move list"></div>
<div class="controls"><button id="first" aria-label="Start">|‹</button><button id="prev" aria-label="Previous move">‹</button><input type="range" min="0" id="slider" aria-label="Scrub moves"><button id="next" aria-label="Next move">›</button><button id="end" aria-label="End">›|</button><button id="flip">Flip</button></div>
<div id="readout" aria-live="polite"></div>
<p class="hint">Use the arrow keys or select a move. Search values describe the player who moved. The opening book supplies the first moves.</p></div></section></main>
<footer>Offline replay · OpenBench results · No live analysis<details><summary>Third-party notices</summary><pre>@LICENSES@</pre></details></footer>
<script>
'use strict';
const {Chess}=(()=>{const exports={};@CHESS@
return exports})();
const pieces=@PIECES@,league=@LEAGUE@,games=@GAMES@;
const $=id=>document.getElementById(id),fmt=(v,p=0)=>v==null?'—':Number(v).toLocaleString('en-US',{maximumFractionDigits:p});
const players=league.standings.slice().sort((a,b)=>a.rank-b.rank),names=Object.fromEntries(players.map(p=>[p.key,p.name]));
const lookup=(a,b)=>league.matches.find(m=>(m.whiteFirst===a&&m.blackFirst===b)||(m.whiteFirst===b&&m.blackFirst===a));
let match,list,entry,white,black,moves,ply,flip=false;
$('count').textContent=players.length+' engines · '+fmt(Object.values(games).reduce((n,g)=>n+g.length,0))+' games';
$('rank').innerHTML=players.map(p=>'<tr><th>'+p.rank+'　'+p.name+'</th><td>'+[p.wins,p.draws,p.losses].join(' · ')+'</td><td>'+fmt(p.points,1)+'</td><td>'+fmt(p.elo)+'</td><td>'+fmt(p.lo)+' … '+fmt(p.hi)+'</td><td>'+fmt(p.depth,2)+'</td><td>'+fmt(p.ms,2)+'</td><td>'+fmt(p.nodes)+'</td><td>'+fmt(p.parameters)+'</td></tr>').join('');
$('matrix').innerHTML='<thead><tr><th>Engine</th>'+players.map(p=>'<th title="'+p.name+'">#'+p.rank+'</th>').join('')+'</tr></thead><tbody>'+players.map(p=>'<tr><th>#'+p.rank+'　'+p.name+'</th>'+players.map(q=>{
 const m=lookup(p.key,q.key);
 if(!m)return '<td class="muted">'+(p===q?'·':'—')+'</td>';
 const n=m.wins+m.draws+m.losses, score=100*(p.key===m.whiteFirst?m.points:n-m.points)/n;
 return '<td><button id="cell'+p.key+q.key+'" data-row="'+p.key+'" data-col="'+q.key+'" class="'+(score>50?'up':score<50?'down':'')+'" title="'+p.name+' vs '+q.name+'">'+fmt(score,1)+'</button></td>'
}).join('')+'</tr>').join('')+'</tbody>';
function choose(a,b){
 match=lookup(a,b);list=games[match.id];
 const [w,l]=a===match.whiteFirst?[match.wins,match.losses]:[match.losses,match.wins];
 document.querySelectorAll('.matrix button').forEach(btn=>btn.classList.toggle('active',btn.id==='cell'+a+b));
 $('pair').textContent=names[a]+' vs '+names[b];
 $('record').textContent=names[a]+' · '+w+' W　'+match.draws+' D　'+l+' L';
 $('game').replaceChildren(...list.map(([n,opening,result],i)=>new Option('Game '+n+' · '+opening+' · '+result,i)));
 load(0);
}
function load(i){
 i=(i+list.length)%list.length;$('game').value=i;entry=list[i];
 const [number,opening,result,termination,sans]=entry;
 [white,black]=number%2?[match.whiteFirst,match.blackFirst]:[match.blackFirst,match.whiteFirst];
 $('event').textContent='OpenBench '+match.id+' · Game '+number+' of '+list.length;
 $('result').textContent=result+' · '+termination;
 const board=new Chess();moves=sans.map(m=>board.move(m));
 $('moves').innerHTML=moves.map((m,i)=>(i%2?'':'<span>'+((i>>1)+1)+'.</span>')+'<button data-ply="'+(i+1)+'" id="m'+(i+1)+'">'+m.san+'</button>').join('');
 $('slider').max=moves.length;ply=0;show(Math.max(0,entry[5].findIndex(Boolean)+1));
}
function show(n){
 if(ply&&$('m'+ply))$('m'+ply).classList.remove('active');
 ply=Math.max(0,Math.min(moves.length,n));$('slider').value=ply;
 const last=moves[ply-1],position=new Chess(last?last.after:moves[0].before);
 const cells=position.board().flat();
 $('board').innerHTML=Array.from({length:64},(_,i)=>{
  const k=flip?63-i:i,p=cells[k],sq='abcdefgh'[k%8]+(8-(k>>3));
  return '<div class="cell'+((i%8+(i>>3))%2?' dark':'')+(last&&[last.from,last.to].includes(sq)?' last':'')+'">'+(p?pieces[p.color+p.type.toUpperCase()]:'')+((i%8===0||i>=56)?'<i>'+sq+'</i>':'')+'</div>';
 }).join('');
 for(const [id,light] of [['top',flip],['bottom',!flip]]){
  const color=light?'White':'Black';
  $(id).innerHTML='<b>'+color+' · '+names[light?white:black]+'</b><span>'+(ply<moves.length&&position.turn()===(light?'w':'b')?'To move':'')+'</span>';
 }
 if(ply){
  const btn=$('m'+ply),box=$('moves');btn.classList.add('active');
  const y=btn.getBoundingClientRect().top-box.getBoundingClientRect().top;
  if(y<2||y>box.clientHeight-30)box.scrollTop+=y-box.clientHeight/2;
 }else $('moves').scrollTop=0;
 const info=entry[5][ply-1];
 $('readout').textContent='Ply '+ply+' / '+moves.length+' · '+(last?last.san:'Starting position')+(info?' · '+info.replace('/',' / depth ').replace(' · ',' · nodes ').replace(/ · (\d+)$/,' · seldepth $1'):ply?' · Book':'');
 $('prev').disabled=$('first').disabled=!ply;
 $('next').disabled=$('end').disabled=ply===moves.length;
}
$('matrix').onclick=e=>{const d=e.target.dataset;if(d.row){choose(d.row,d.col);$('replay').scrollIntoView({block:'nearest'})}};
$('game').onchange=e=>load(Number(e.target.value));
$('back').onclick=()=>load(Number($('game').value)-1);$('forward').onclick=()=>load(Number($('game').value)+1);
$('slider').oninput=e=>show(Number(e.target.value));
$('moves').onclick=e=>{if(e.target.dataset.ply)show(Number(e.target.dataset.ply))};
$('prev').onclick=()=>show(ply-1);$('next').onclick=()=>show(ply+1);
$('first').onclick=()=>show(0);$('end').onclick=()=>show(moves.length);$('flip').onclick=()=>{flip=!flip;show(ply)};
document.onkeydown=e=>{if(!['SELECT','INPUT'].includes(e.target.tagName)&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(ply+(e.key==='ArrowLeft'?-1:1))}};
const first=league.matches[0];choose(first.whiteFirst,first.blackFirst);
</script></html>"""


def build(source=WORK / "league.json", pgn=WORK / "league.pgn", out=OUT):
    data = json.loads(source.read_bytes())
    matches = data["matches"]
    games = read_games(pgn.read_text(encoding="utf-8-sig"), matches)
    modules = ROOT / "node_modules"
    def js(v):
        return json.dumps(v,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    if data.get("preview"):
        for row in data["standings"]:
            row.update(elo=None,lo=None,hi=None)
    assets = dict(LOGO=b64encode((ROOT/"public/jepafish.png").read_bytes()).decode(),
        RATING="Preview · Elo is pending." if data.get("preview") else "Elo is relative to NNUE 512.",
        PIECES=subprocess.check_output(["node","--input-type=module","-e",PIECES],cwd=ROOT,text=True),
        CHESS=(modules/"chess.js/dist/cjs/chess.js").read_text(encoding="utf8").split("//# sourceMappingURL")[0],
        LICENSES=escape("\n\n".join(k+"\n"+(modules/k/"LICENSE").read_text(encoding="utf8") for k in ("chess.js","react-chessboard"))),
        LEAGUE=js(dict(standings=data["standings"],matches=matches)),GAMES=js(games))
    page=PAGE
    for name,val in assets.items():
        page=page.replace("@"+name+"@",val)
    out.write_text(page,encoding="utf8")
    print(out,out.stat().st_size,"bytes",len(games),"pairings",sum(map(len,games.values())),"games")


if __name__=="__main__":
    build()
