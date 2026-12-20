"""Generate a self-contained position-by-position comparison of the two 712 models."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from io import StringIO
import json
import os
import re
import subprocess
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import chess.pgn
import numpy as np

if __package__:
    from .first_explorer import ROOT, PIECES
else:
    from first_explorer import ROOT, PIECES

sys.path.insert(0, str(ROOT))
from training.prepare import encode

PGN = ROOT / "runs/scale/league.pgn"
NAMED = ROOT / "models/named/named712.nnue"
STANDARD = ROOT / "models/scale/medium-free.nnue"
OUTPUT = ROOT / "runs/named/Concepts.html"
SLOTS = np.array([252,608,253,609,254,610,255,611])
SCALES = np.repeat([40.,100.,100.,100.], 2)
ROUNDS = {440: [1,12,23,34,45], 439: [56,67,78,89,100]}


def weights(path):
    values = np.fromfile(path, dtype="<f4")
    assert len(values)==280181 and np.isfinite(values).all()
    features, bias, head, intercept = np.split(values, [768*356,769*356,769*356+9*712])
    return features.reshape(768,356),bias,head.reshape(9,712),intercept


def frame(board, models, last=None):
    features, truth = encode(board)
    side = int(not board.turn)
    sign = (-1 if side else 1)
    order = np.arange(8)^side
    x = np.array([i for i in features if i!=768])
    reflected = ((x+384)%768)^56
    ids = np.stack((x,reflected))[::sign]
    columns = [np.asarray(truth)]
    for table,bias,head,intercept in models:
        z = (table[ids].sum(axis=1,dtype=np.float32)+bias).clip(0,1).reshape(-1)
        out = head @ z + intercept
        columns.append(out[1:][order])
    # 'out' and 'z' refer to the named model. Decompose the neural row in
    # White's direction using the unrounded activation and coefficient.
    np.testing.assert_array_equal(out[1:], z[SLOTS])
    cp = z.astype(np.float64)*head[0]*sign*100
    named = cp[SLOTS[order]]
    latent = float(cp.sum()-named.sum())
    constant = float(intercept[0])*sign*100
    total = float(cp.sum()+constant)
    assert abs(total-float(out[0])*sign*100)<.005
    cells = ['.']*64
    for sq, piece in board.piece_map().items():
        cells[sq^56]=piece.symbol()
    # Store FP32 model predictions at full precision, then format for display.
    return dict(board=''.join(cells), turn=side, changed=[] if not last else
                [last.from_square^56,last.to_square^56],
                values=(np.stack(columns,axis=1)*SCALES[:,None]).tolist(),
                named=named.tolist(),latent=latent,bias=constant,total=total)


def sample():
    models = [weights(STANDARD),weights(NAMED)]
    np.testing.assert_array_equal(models[1][2][1:],np.eye(712,dtype=np.float32)[SLOTS])
    assert not models[1][3][1:].any()
    games=[]
    for text in re.split(r'(?m)(?=^\[Event ")',PGN.read_text(encoding="utf-8-sig")):
        if not text.strip():
            continue
        h = dict(re.findall(r'^\[(\w+) "(.*)"\]$',text.split("\n\n",1)[0],re.M))
        event,number=int(h["Event"].split()[-1]),int(h["Round"])
        if number not in ROUNDS.get(event,[]):
            continue
        game=chess.pgn.read_game(StringIO(text))
        if game.errors:
            raise ValueError(game.errors)
        b=game.board()
        frames=[frame(b,models)]
        sans=[]
        for move in game.mainline_moves():
            sans.append(b.san(move))
            b.push(move)
            frames.append(frame(b,models,move))
        players=["JEPA 712","JEPA 512" if event==440 else "JEPA 912"]
        if number%2==0:
            players.reverse()
        games.append(dict(event=event,number=number,players=players,result=h["Result"],
                          opening=h["Opening"],moves=sans,frames=frames))
    games.sort(key=lambda g:g["number"])
    assert len(games)==10 and len({g["opening"].split()[0] for g in games})==10
    all_frames=[f["values"] for game in games for f in game["frames"]]
    values=np.array(all_frames)
    mae=np.abs(values[:,:,1:]-values[:,:,:1]).mean(0)
    return dict(games=games,mae=mae.tolist(),positions=len(values))


HTML=r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>JEPAfish Arena · Named concepts</title>
<style>
:root{color-scheme:dark;--tan:#f2c385;--muted:#b9b2a6;--line:#413b34;--bg:#171512;--teal:#96d5bf;--panel:#211f1b}
*{box-sizing:border-box}
body{margin:0;font:14px/1.5 'Segoe UI',system-ui,sans-serif;background:#141311;color:#faf4e9;font-variant-numeric:tabular-nums}
header,main,footer{width:min(1190px,96vw);margin:auto}
header,.row,nav,.identity,.controls,.tabs{display:flex;align-items:center;gap:9px}
header,.row{justify-content:space-between}header{padding:19px 0}
header img{width:58px;aspect-ratio:1}h1,h2,p{margin:0}h1{font-size:24px;line-height:1.25;letter-spacing:-.7px}
h2{font-size:17px;letter-spacing:-.3px}small,.label{color:var(--tan);font-size:11px;letter-spacing:1.15px;font-weight:650;text-transform:uppercase}
p,footer,.muted{color:var(--muted);font-size:13px}
button,select{cursor:pointer;border:1px solid #54493a;background:#322c24;color:inherit;font:600 13px/1.4 'Segoe UI',sans-serif;padding:7px 10px;border-radius:6px}
:focus-visible{outline:2px solid var(--teal)}button:hover,select:hover{border-color:var(--tan)}button:disabled{opacity:.45;cursor:default}
input,select{flex:1;min-width:0;accent-color:var(--tan)}nav{max-width:54%;min-width:42%}
main{display:grid;grid-template-columns:minmax(330px, .8fr) minmax(540px,1.2fr);gap:14px;align-items:start}
section{border-radius:13px;background:var(--panel);border:1px solid #38342d;padding:17px;min-width:0}
aside{display:grid;gap:14px;min-width:0}.strip{padding-bottom:10px;border-bottom:1px solid var(--line)}
#board{display:grid;grid-template-columns:repeat(8,1fr);border-radius:5px;overflow:hidden}
.cell{display:grid;place-items:center;background:#efdcbb;aspect-ratio:1;position:relative}
.dark{background:#956e4e}.last:before{content:"";position:absolute;inset:0;background:#f8bd36b3}
.cell svg{width:93%;height:93%;position:absolute}.cell i{position:absolute;top:2px;left:2px;color:#69472b;font:600 10px/1 Arial}
.cell em{position:absolute;bottom:2px;right:3px;color:#69472b;font:600 10px/1 Arial}.dark i,.dark em{color:#fff4d6}
.player{padding:7px 0;font-size:13px}.player span{color:var(--muted);font-size:12px}.controls{gap:6px;margin-top:7px}
#moves{background:var(--bg);padding:8px;border-radius:7px;overflow:auto;height:126px;margin-top:10px;line-height:2.02}
#moves span{color:#ac9b85;margin:0 2px 0 7px;font-size:12px}
#moves button{font-weight:500;background:none;border:0;padding:3px 5px;color:inherit}#moves button:hover{color:var(--tan)}
#moves button.active,.tabs button[aria-pressed=true]{color:#20180f;background:var(--tan);border-color:var(--tan)}
.tabs{gap:4px}.tabs button{font-size:12px;padding:5px 9px}
table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap;font-size:14px;margin:9px 0 12px}
th,td{padding:6px 5px;border-bottom:1px solid var(--line)}th:first-child{text-align:left;padding-left:0}th{font-weight:600}
thead{font-size:12px;color:var(--muted)}th span{display:block;color:var(--muted);font-size:11px;font-weight:400}
td.side{text-align:left;font-size:12px;color:var(--muted)}.gold{color:var(--tan)}.teal{color:var(--teal)}
td.exact{background:#2b2822;font-weight:650}.delta{font-size:12px;color:#bcb5a9}
td.best{color:var(--teal)}.score{font-size:20px;font-weight:700;line-height:1.2;letter-spacing:-.3px}
#terms td,#terms th{padding-block:4px}.sum{font-weight:650}.hint{margin-top:8px}
#note{margin-top:10px;padding:9px 12px;background:#322a20;border-left:3px solid var(--tan);color:#eed9b7}
footer{padding:14px 0 25px}details{border-top:1px solid var(--line);padding:10px 1px}
summary{cursor:pointer;font-weight:600;color:#eadfcd}details p{margin-top:6px}
pre{white-space:pre-wrap;overflow-wrap:anywhere}.scroll{overflow-x:auto}.label{letter-spacing:.8px}
@media(max-width:940px){header,main,footer{max-width:675px}header{flex-wrap:wrap}nav{min-width:100%}main{grid-template-columns:1fr}
#board,.player{max-width:390px;margin:auto}#moves{height:82px}}
@media(max-width:550px){body{font-size:12px}section{padding:11px}p,footer,.muted{font-size:12px}h1{font-size:20px}h2{font-size:15px}
table,thead,td.side,.delta{font-size:11px}td,th{padding:6px 3px}th span{font-size:10px}header img{width:46px}
.row{flex-wrap:wrap;gap:6px}.controls{gap:4px}button,select{font-size:12px;padding:6px}.tabs button{font-size:11px;padding:4px 6px}}
</style>
<header><div class="identity"><img src="data:image/png;base64,@LOGO@" alt=""><div><small>JEPAfish Arena · 712 activations</small><h1>Named concepts</h1>
<p>Retrospective position diagnostics</p></div></div>
<nav aria-label="Select a recorded game"><button id="back" aria-label="Previous game">←</button><select id="game" aria-label="Game"></select><button id="forward" aria-label="Next game">→</button></nav></header>
<main><section>
<div class="row strip"><div><small id="event"></small><h2 id="opening"></h2></div><strong id="result"></strong></div>
<div id="top" class="row player"></div><div id="board"></div><div id="bottom" class="row player"></div>
<div class="controls"><button id="start" aria-label="Initial position">|‹</button><button id="prev" aria-label="Previous ply">‹</button>
<input id="seek" type="range" min="0" aria-label="Replay ply"><button id="next" aria-label="Next ply">›</button>
<button id="end" aria-label="Final position">›|</button><button id="flip">Flip</button></div>
<div class="row hint"><strong id="ply" aria-live="polite"></strong><span class="muted">← → Step through moves</span></div>
<div id="moves" aria-label="Move list"></div>
<p class="hint">The boards come from earlier Arena games. Both 712 models were evaluated again on every position. The named model did not play these games.</p>
</section><aside><section>
<div class="row"><h2>Concept accuracy</h2><div class="tabs"><button id="here" aria-pressed="true">This position</button><button id="all" aria-pressed="false">10 games</button></div></div>
<div class="scroll"><table aria-label="Position concepts and prediction errors"><thead id="fields"></thead><tbody id="values"></tbody></table></div>
<p id="guide"></p><p class="hint">The standard model uses a learned readout. The named model exposes four dedicated activations per perspective. Both estimate the current position.</p>
<p id="note"></p>
</section><section>
<div class="row"><div><small>Named model · current board</small><h2>What reaches the value score?</h2></div>
<div class="score gold" id="total"></div></div>
<div class="scroll"><table aria-label="Signed neural contributions in centipawns"><thead><tr><th>Channel group</th><th>White</th><th>Black</th><th>Net cp</th></tr></thead><tbody id="terms"></tbody></table></div>
<p>Positive contributions favor White. Each dedicated activation is multiplied by its value-row weight. The other 704 activations can encode related features too. This is the raw neural score before rounding, the rules blend and search.</p>
</section></aside></main>
<footer><details><summary>How the reference values are calculated</summary>
<p>All reference values come from the same deterministic function used to label training boards. Each side is measured separately. One point on the three positional scales is 0.01 in training units.</p>
<p><b>Material</b> counts pawns at 1, knights and bishops at 3, rooks at 5 and queens at 9. Training divides by 40. The display converts back to pawns.</p>
<p><b>Space</b> counts distinct squares attacked on the opposing half, divided by 32 and displayed on a 0–100 scale.</p>
<p><b>Activity</b> counts the squares each knight, bishop, rook and queen attacks, excluding friendly targets. Sum across pieces, cap at 48 and divide by 48. The same square may count for multiple attackers.</p>
<p><b>King safety</b> starts at 65. Add 11 per adjacent friendly pawn and subtract 16 per attacked square around the king or on its own square. Clamp to 0–100.</p>
</details>
<details><summary>Data, weights and interpretation</summary>
<p>Each encoder clips activations to [0, 1]. The named model reads units 252–255 in each 356-unit view, counting from zero. Predictions use the exported FP32 weights. Standard linear estimates can fall outside the physical range. We calculate errors before rounding.</p>
<p>Five games from each pairing use alternating colors on ten distinct openings. The aggregate includes the starting positions and every subsequent ply, including repeated boards. These related observations illustrate behavior and do not establish tournament strength.</p>
<pre>@PROVENANCE@</pre></details>
<details><summary>Chess piece artwork and license</summary><pre>@LICENSE@</pre></details></footer>
<script>
'use strict';
const pieces=@PIECES@,data=@DATA@,names=['Material','Space','Activity','King safety'];
const $=id=>document.getElementById(id);
const num=x=>(Math.abs(x)<.005?0:x).toFixed(2),signed=x=>(x>=.005?'+':'')+num(x);
let g,ply,flipped=false,aggregate=false;
function table(frame){
 $('here').setAttribute('aria-pressed',String(!aggregate));$('all').setAttribute('aria-pressed',String(aggregate));
 $('fields').innerHTML='<tr><th>Concept</th><th>Side</th>'+(aggregate?'<th>Standard MAE</th><th class="gold">Named MAE</th><th>Lower error</th>':'<th>Exact</th><th>Standard</th><th>Error</th><th class="gold">Named</th><th>Error</th>')+'</tr>';
 const diffs=[];
 $('values').innerHTML=frame.values.map(([truth,s,n],i)=>{
   const label=i%2?'':'<th rowspan="2">'+names[i>>1]+'<span>'+(i?'points':'pawns')+'</span></th>';
   const [a,b]=aggregate?data.mae[i]:[s-truth,n-truth],d=Math.abs(a)-Math.abs(b);
   diffs.push(d/(i<2?40:100));
   const row=aggregate?'<td>'+num(a)+'</td><td class="gold">'+num(b)+'</td><td class="teal">'+(Math.abs(d)<.005?'Even':d>0?'Named':'Standard')+'</td>':
     '<td class="exact">'+num(truth)+'</td><td>'+num(s)+'</td><td class="delta '+(d<-.005?'best':'')+'">'+signed(a)+'</td><td class="gold">'+num(n)+'</td><td class="delta '+(d>.005?'best':'')+'">'+signed(b)+'</td>';
   return '<tr>'+label+'<td class="side">'+(i%2?'Black':'White')+'</td>'+row+'</tr>';
 }).join('');
 $('guide').textContent=aggregate?'Mean absolute error (MAE) over all '+data.positions.toLocaleString('en-US')+' positions. Smaller values indicate closer estimates.':'Error equals estimate minus the exact rule value. Green marks the closer estimate. Space, activity and safety use a 0–100 scale.';
 const k=diffs.map(Math.abs).indexOf(Math.max(...diffs.map(Math.abs))),d=diffs[k];
 $('note').textContent='Largest difference in normalized accuracy · '+(k%2?'Black':'White')+' '+names[k>>1].toLowerCase()+'. '+(d>0?'Named':'Standard')+' reduces absolute error by '+num(Math.abs(d)*(k<2?40:100))+(k<2?' pawns':' points')+(aggregate?' on average.':' here.');
 const group=(name,x,cls='')=>'<tr class="'+cls+'"><th colspan="3">'+name+'</th><td>'+signed(x)+'</td></tr>';
 $('terms').innerHTML=names.map((name,i)=>{
  const w=frame.named[i*2],b=frame.named[i*2+1];
  return '<tr><th>'+name+'</th><td>'+signed(w)+'</td><td>'+signed(b)+'</td><td>'+signed(w+b)+'</td></tr>';
 }).join('')+group('Eight dedicated activations',frame.named.reduce((a,b)=>a+b,0),'sum gold')+group('Other 704 activations',frame.latent)+group('Value bias',frame.bias);
 $('total').textContent=signed(frame.total)+' cp';
}
function show(n){
 if(ply&&$('p'+ply))$('p'+ply).classList.remove('active');
 ply=Math.max(0,Math.min(g.moves.length,n));$('seek').value=ply;
 const f=g.frames[ply];table(f);
 $('board').innerHTML=Array.from(f.board,(_,i)=>{
   const j=flipped?63-i:i,s=f.board[j],piece=s==='.'?'':pieces[(s===s.toLowerCase()?'b':'w')+s.toUpperCase()];
   const rank=i%8?'':'<i>'+(8-(j>>3))+'</i>',file=i<56?'':'<em>'+'abcdefgh'[j%8]+'</em>';
   return '<div class="cell'+((i%8+(i>>3))%2?' dark':'')+(f.changed.includes(j)?' last':'')+'">'+piece+rank+file+'</div>';
 }).join('');
 for(const [id,side] of [['top',Number(!flipped)],['bottom',Number(flipped)]]){
   $(id).innerHTML='<b>'+(side?'Black':'White')+' · '+g.players[side]+'</b><span>'+(ply<g.moves.length&&side===f.turn?'To move':'')+'</span>';
 }
 $('ply').textContent='Ply '+ply+' / '+g.moves.length+' · '+(ply?g.moves[ply-1]:'Starting position');
 if(ply){
  const btn=$('p'+ply),box=$('moves');btn.classList.add('active');
  const y=btn.getBoundingClientRect().top-box.getBoundingClientRect().top;
  if(y<0||y>box.clientHeight-28)box.scrollTop+=y-box.clientHeight/2;
 }else $('moves').scrollTop=0;
 $('prev').disabled=$('start').disabled=ply===0;$('next').disabled=$('end').disabled=ply===g.moves.length;
}
function load(index){
 const i=(index+data.games.length)%data.games.length;
 $('game').value=i;g=data.games[i];ply=0;
 $('event').textContent='OpenBench '+g.event+' · Game '+g.number;
 $('opening').textContent=g.opening;$('result').textContent=g.result;
 $('moves').innerHTML=g.moves.map((m,i)=>(i%2?'':'<span>'+((i>>1)+1)+'.</span>')+'<button id="p'+(i+1)+'" data-ply="'+(i+1)+'">'+m+'</button>').join('');
 $('seek').max=g.moves.length;show(Math.min(24,Math.floor(g.moves.length/2)));
}
$('game').replaceChildren(...data.games.map((g,i)=>new Option((i+1)+' / 10 · '+g.players.join(' vs ')+' · '+g.result,i)));
$('game').onchange=e=>load(Number(e.target.value));$('back').onclick=()=>load(Number($('game').value)-1);$('forward').onclick=()=>load(Number($('game').value)+1);
$('seek').oninput=e=>show(Number(e.target.value));$('moves').onclick=e=>{if(e.target.dataset.ply)show(Number(e.target.dataset.ply))};
$('start').onclick=()=>show(0);$('end').onclick=()=>show(g.moves.length);$('prev').onclick=()=>show(ply-1);$('next').onclick=()=>show(ply+1);
$('flip').onclick=()=>{flipped=!flipped;show(ply)};
$('here').onclick=()=>{aggregate=false;table(g.frames[ply])};$('all').onclick=()=>{aggregate=true;table(g.frames[ply])};
document.onkeydown=e=>{if(!['SELECT','INPUT'].includes(e.target.tagName)&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(ply+(e.key==='ArrowLeft'?-1:1))}};
load(0);
</script></html>"""


def build():
    data=sample()
    pieces=subprocess.check_output(["node","--input-type=module","-e",PIECES],cwd=ROOT,text=True)
    provenance="\n".join(p.name+" SHA-256 "+sha256(p.read_bytes()).hexdigest() for p in
                         (NAMED,STANDARD,PGN,ROOT/"training/prepare.py"))
    assets=dict(LOGO=b64encode((ROOT/"public/jepafish.png").read_bytes()).decode(),
                PIECES=pieces,DATA=json.dumps(data,allow_nan=False,separators=(",",":")).replace("<","\\u003c"),
                PROVENANCE=provenance,
                LICENSE=escape((ROOT/"node_modules/react-chessboard/LICENSE").read_text(encoding="utf8")))
    page=HTML
    for name,value in assets.items():
        page=page.replace("@"+name+"@",value)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(page,encoding="utf8")
    print(OUTPUT,OUTPUT.stat().st_size,"bytes",data["positions"],"positions")


if __name__=="__main__":
    build()
