"""Build the offline JEPA-first concept explorer from the actual model and Arena assets."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models/JEPA-first.nnue"
PUBLISHED = ROOT / "models/JEPAfish-v1.nnue"
OUT = ROOT / "runs/first/JEPA-first.html"

PIECES = """
import {defaultPieces} from 'react-chessboard'
import {createElement} from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
console.log(JSON.stringify(Object.fromEntries(Object.entries(defaultPieces)
  .map(([key, Piece]) => [key, renderToStaticMarkup(createElement(Piece))]))))
"""

HTML = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>JEPA-first · Position explorer</title>
<style>
*{box-sizing:border-box}
:root{color-scheme:dark;--gold:#f3c785;--muted:#c0b6a8;--line:#433b33;--panel:#201d19;--pad:clamp(14px,2vw,24px)}
body{margin:0;background:#141311;color:#fff9ef;font:14px/1.5 'Segoe UI',Arial,sans-serif;font-variant-numeric:tabular-nums}
header,main,footer{width:min(1120px,96vw);margin:auto}
header,.row,form,.choices,.left{display:flex;align-items:center;gap:10px}
header,.row{justify-content:space-between}
header{padding:20px 0 18px}
header img{width:52px;border-radius:50%}
h1,h2,p{margin:0}
h1{font-size:22px;letter-spacing:-.6px;line-height:1.25}
h2{font-size:16px;letter-spacing:-.2px}
small,.eyebrow{font-size:11px;letter-spacing:1.2px;text-transform:uppercase;font-weight:650}
small{color:var(--muted)}
.eyebrow{color:var(--gold)}
button,input,select{font:inherit;background:#2b2721;border:1px solid #514638;border-radius:6px;padding:8px 12px;color:inherit;min-width:0}
button,select{cursor:pointer;font-weight:600}
button:hover,select:hover{border-color:var(--gold)}
button:disabled{cursor:auto;opacity:.45}
:focus-visible{outline:2px solid #7adad4;outline-offset:2px;z-index:2}
button.primary,button[aria-pressed=true]{background:var(--gold);border-color:var(--gold);color:#241806}
form{background:#201d19;border-block:1px solid var(--line);padding:10px 14px;margin-bottom:16px}
input{font:13px/1.62 Consolas,monospace;flex:1;background:#181612}
#error{color:#ffb098;margin:-4px 0 14px}
#error:empty{display:none}
main{display:grid;grid-template-columns:minmax(290px, .9fr) minmax(460px,1.1fr);gap:16px;align-items:start}
section{background:var(--panel);border:1px solid #373029;border-radius:12px;padding:var(--pad);min-width:0}
#board{display:grid;grid-template-columns:repeat(8,1fr);overflow:hidden;border-radius:4px;margin:14px 0}
.sq{padding:0;border:0;border-radius:0;aspect-ratio:1;background:#efdcbb;position:relative;display:grid;place-items:center}
.sq.dark{background:#966e4f}
.sq.on,.sq:hover{background:#e2aa4c}
.sq.target:after{content:"";position:absolute;width:27%;height:27%;background:#2c241b60;border-radius:50%}
.sq.target svg+span:after{content:"";position:absolute;inset:2px;border:3px solid #34241280;border-radius:50%}
.sq svg{width:91%;height:91%;position:absolute}
.sq i,.sq b{position:absolute;left:3px;top:0;color:#885f42;font:600 10px/1.4 Arial}
.sq b{left:auto;right:3px;bottom:0;top:auto}
.dark i,.dark b{color:#f5dfb9}
.hint,footer{font-size:13px;color:var(--muted)}
.hint{margin-top:12px}
.toolbar button,.toolbar select,.choices button{font-size:13px;padding:6px 10px}
.choices{gap:4px}
.scores{display:grid;grid-template-columns:1fr 1fr .85fr;margin:14px 0 10px;gap:12px}
.scores div{border-left:2px solid #635648;padding-left:12px}
.scores div:nth-child(2){border-color:var(--gold);color:var(--gold)}
.scores strong{display:block;font-size:clamp(23px,3vw,34px);line-height:1.25;letter-spacing:-.5px;white-space:nowrap}
table{width:100%;border-collapse:collapse;margin:12px 0 0;text-align:right;white-space:nowrap}
th,td{padding:6px 5px;border-bottom:1px solid var(--line)}
table:first-of-type{table-layout:fixed}
table:first-of-type th:first-child{width:25%}
th:first-child{text-align:left;padding-left:0}
td:last-child,th:last-child{padding-right:0}
thead th{font-size:12px;color:var(--muted);font-weight:600;line-height:1.35}
tbody th,tfoot th{font-weight:600}
td.gold,th.gold,.total{color:var(--gold)}
.group th{text-align:center;border-bottom:none;padding:7px 0 0}
td span{display:block;height:3px;width:100%;background:#494137;margin-top:5px;border-radius:4px;overflow:hidden}
td span i{display:block;height:100%;background:#dcd6cc}
.gold span i{background:var(--gold)}
.sep{margin-top:19px}
footer{margin-top:16px;margin-bottom:26px;line-height:1.7}
details{border-top:1px solid var(--line);padding:10px 2px}
summary{cursor:pointer;font-weight:600;color:#e6d9c8}
details p{margin-top:7px}
#published{margin-top:18px;padding:14px 0 0}
#published summary{color:var(--gold);font-size:15px}
#published .hint{margin-top:9px}
#published .blend{table-layout:auto}
#published .blend th:first-child{width:auto}
#published .v1concepts{table-layout:fixed}
#published .v1concepts th:first-child{width:25%}
#published .v1concepts :is(td,th){font-size:12px;padding-inline:2px}
@media(min-width:881px) and (max-width:1000px),(max-width:400px){
 #published .v1concepts :is(td,th){font-size:11px}
}
pre{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:880px){
 main{grid-template-columns:1fr}header,main,footer{width:min(96vw,610px)}#board{max-width:360px;margin:12px auto}
 header img{width:42px}header{gap:3px}h1{font-size:19px}header select{max-width:34vw;font-size:12px;padding:7px 4px}
 form{padding:9px 8px;gap:5px}input{font-size:12px}th,td{padding:8px 2px} .scores div{padding-left:7px}
}
@media(max-width:510px){
 body{font-size:12px}section{padding:12px}small,.eyebrow{font-size:10px;letter-spacing:.65px}
 .choices button,.toolbar button,.toolbar select{padding:6px 8px;font-size:12px}
 .scores{gap:5px}.scores strong{font-size:22px}h2{font-size:14px}
 thead th{font-size:11px}header img{width:36px}.hint{font-size:12px}th,td{font-size:11px}
}
</style>
<header>
 <div class="left"><img alt="" src="data:image/png;base64,@LOGO@">
  <div><div class="eyebrow">JEPAfish · Research</div><h1>JEPA-first NNUE</h1></div>
 </div>
 <select id="examples" aria-label="Example positions">
  <option value="custom" disabled>Custom position</option>
  <option value="french" selected>French Defense</option>
  <option value="start">Starting position</option>
  <option value="tactic">King in check</option>
  <option value="end">Pawn ending</option>
 </select>
</header>
<div style="width:min(1120px,96vw);margin:auto">
 <form id="load"><label for="fen" class="eyebrow">FEN</label>
 <input id="fen" autocomplete="off" spellcheck="false" required><button class="primary">Load position</button></form>
 <div role="alert" id="error"></div>
</div>
<main>
 <section>
  <div class="row"><h2 id="turn"></h2><small id="ply"></small></div>
  <div id="board" aria-label="Chess position"></div>
  <div class="row toolbar"><button id="undo">Undo</button><button id="flip">Flip board</button>
   <select id="promote" aria-label="Promote to"><option value="q">Queen</option><option value="r">Rook</option><option value="b">Bishop</option><option value="n">Knight</option></select></div>
  <p class="hint">Select a piece, then its destination. Choose a promotion piece before moving a pawn to the last rank.</p>
  <details id="published">
   <summary>Compare with published JEPAfish v1</summary>
   <p class="hint">Trained on one million games. Scores are in centipawns from White’s perspective, before search.</p>
   <table class="blend" aria-label="Published JEPAfish v1 scores in centipawns">
    <thead><tr><th>JEPAfish v1</th><th>Current</th><th class="gold" id="v1h"></th></tr></thead>
    <tbody><tr><th>Neural value</th><td id="neural"></td><td id="neuralFuture" class="gold"></td></tr>
     <tr><th>Piece-square rules</th><td id="rules"></td><td>—</td></tr></tbody>
    <tfoot class="total"><tr><th>50/50 static score</th><td id="blend"></td><td>—</td></tr></tfoot>
   </table>
   <p class="hint" id="formula"></p>
   <p class="hint">The fixed rules score material and piece placement. With fewer than 14 pieces, they reward a centralized king. JEPA forecasts a representation, so there is no future board to score with those rules.</p>
   <h2 class="sep">What drives move selection?</h2>
   <p class="hint">At the root of alpha-beta search, v1 forecasts from the board <em>after</em> each candidate move. It divides that candidate’s predicted neural change by 12, truncates toward zero and caps the adjustment at ±16 cp. Terminal positions receive no adjustment. The forecast shown here starts one ply earlier and does not set the bonus.</p>
   <h2 class="sep">Separate concept estimates</h2>
   <p class="hint">JEPAfish v1 predicts these bars separately from its neural value. The JEPA-first pilot uses the four weighted concept differences as its entire static score.</p>
   <table class="v1concepts" aria-label="Published JEPAfish v1 concept estimates">
    <thead><tr class="group"><th></th><th colspan="2">Current</th><th class="gold" colspan="2" id="v1label"></th></tr>
     <tr><th>Concept</th><th>White</th><th>Black</th><th class="gold">White</th><th class="gold">Black</th></tr></thead>
    <tbody id="v1values"></tbody>
   </table>
  </details>
 </section>
 <section>
  <div class="row"><h2>Forecast horizon</h2><div class="choices" id="horizons">
    <button data-h="0">Auto</button><button data-h="4">4</button><button data-h="6">6</button><button data-h="8">8</button>
  </div></div>
  <p class="hint" id="rule"></p>
  <div class="scores" aria-live="polite"><div><small>Current</small><strong id="current"></strong></div>
   <div><small id="future"></small><strong id="projected"></strong></div>
   <div><small>Change</small><strong id="delta"></strong></div>
  </div>
  <p class="hint">Scores are in pawns. Positive favors White. Both estimates precede alpha-beta search.</p>
  <table aria-label="Predictions by color">
   <thead><tr class="group"><th></th><th colspan="2">Current</th><th class="gold" colspan="2" id="forecastLabel"></th></tr>
   <tr><th>Concept</th><th>White</th><th>Black</th><th class="gold">White</th><th class="gold">Black</th></tr></thead>
   <tbody id="values"></tbody>
  </table>
  <div class="row sep"><h2>Score contributions</h2><small>Centipawns</small></div>
  <table aria-label="Contributions to the score"><thead><tr><th>Concept</th><th>Current</th>
   <th class="gold">Forecast</th><th>Change</th></tr></thead>
   <tbody id="parts"></tbody><tfoot id="total" class="total"></tfoot>
  </table>
  <p class="hint">White minus Black. One pawn of material counts for 100 cp. One point of activity counts for 2 cp. Each space or king safety point counts for 1 cp.</p>
 </section>
</main>
<footer>
 <details><summary>How to read these estimates</summary>
 <p>The NNUE encoder turns the board into 512 numbers. A shared readout estimates the four concepts from the current representation and from the future representation predicted by JEPA. It does not specify which moves will occur. No search runs in this viewer.</p>
 <p>The forecast starts at the displayed position. During a search the engine also forecasts from the position after each candidate move. The horizon counts individual moves by either side. Auto selects four plies in check, with a promotion or at least four captures, eight without captures, and six otherwise.</p>
 <p>Material uses pawn units. Space, activity and king safety use a 100-point scale. Estimates can fall outside the training range. Bars are bounded for display. Score terms use unrounded values with any final rounding difference distributed so the columns add up. A terminal board still has network outputs, but no continuation to predict.</p>
 <p>Evaluation uses piece placement and side to move. Castling and en passant rights affect legal moves. The model runs locally. No data leaves this page.</p>
 <pre>JEPA-first model SHA-256 @HASH@
JEPA-first predictors SHA-256 @PREDHASH@
JEPAfish v1 model SHA-256 @V1HASH@
JEPAfish v1 predictors SHA-256 @V1PREDHASH@</pre></details>
 <details><summary>Third-party notices</summary><pre>@LICENSES@</pre></details>
</footer>
<script>
'use strict';
const {Chess}=(()=>{const exports={};@CHESS@
return exports})();
const pieces=@PIECES@;
const $=id=>document.getElementById(id);
const decode=s=>new Float32Array(Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer);
const pilotNet=decode('@MODEL@'), pilotPred=decode('@PRED@');
const v1=decode('@V1@'), v1pred=decode('@V1PRED@');
const f=Math.fround,clip=x=>Math.max(0,Math.min(1,x)),round=x=>Math.sign(x)*Math.round(Math.abs(x));
const names=['Material','Space','Activity','King safety'];
const samples={
 french:'r2q1rk1/pp3p2/2n1bn1p/2bp2p1/P6B/2NB1N1P/1PP2PP1/R2Q1RK1 w - - 0 13',
 start:new Chess().fen(),tactic:'rnbqk1nr/pppp1ppp/8/4p3/1b1PP3/8/PPP2PPP/RNBQKBNR w KQkq - 1 3',
 end:'8/5pk1/6p1/4P2p/3K3P/5PP1/8/8 b - - 0 35'
};
function embed(cells,side,net=pilotNet){
 const z=new Float32Array(512);
 for(let view=0;view<2;view++){
   const offset=256*view,black=side^view;
   z.set(net.subarray(196608,196864),offset);
   for(let sq=0;sq<64;sq++){
     const p=cells[sq^56];if(!p)continue;
     const type='pnbrqk'.indexOf(p.type)+6*((p.color==='b')^black);
     const row=256*(64*type+(sq^(black*56)));
     for(let j=0;j<256;j++)z[offset+j]+=net[row+j];
   }
 }
 return z.map(clip);
}
function dot(w,start,x){
 const sum=new Float32Array(8);
 for(let i=0;i<x.length;i++)sum[i&7]+=w[start+i]*x[i];
 const a=[0,1,2,3].map(i=>f(sum[i]+sum[i+4]));
 return f(f(a[0]+a[2])+f(a[1]+a[3]));
}
function forecast(z,h,pred=pilotPred){
 const k=(h-4)/2*66112, mid=new Float32Array(64);
 for(let j=0;j<64;j++)mid[j]=Math.max(0,f(dot(pred,k+512*j,z)+pred[k+32768+j]));
 return z.map((x,i)=>clip(f(f(x+dot(pred,k+32832+i*64,mid))+pred[k+65600+i])));
}
function read(z,side,net=pilotNet){
 const head=i=>f(dot(net,196864+i*512,z)+net[201472+i]);
 const values=names.map((_,i)=>[0,1].map(c=>f(head(1+2*i+(c^side))*(i===0?40:100))));
 const total=(side?-1:1)*round(Math.max(-20000,Math.min(20000,f(head(0)*100))));
 if(net===v1)return {total,values:values.map(pair=>pair.map(n=>round(f(Math.min(100,Math.max(0,n))*10))/10))};
 const raw=values.map(([w,b],i)=>(w-b)*[100,1,2,1][i]);
 const parts=raw.map(round);
 const error=raw.map((x,i)=>x-parts[i]);
 let d=total-parts.reduce((a,b)=>a+b,0);
 if(Math.abs(d)>3)throw Error('Check score coefficients for this model.');
 while(d){
   const sign=Math.sign(d),i=error.indexOf(sign>0?Math.max(...error):Math.min(...error));
   parts[i]+=sign;error[i]-=sign;d-=sign;
 }
 return {values,parts,total};
}
const signed=(n,d=0)=>(n>0?'+':n<0?'−':'')+Math.abs(n).toFixed(d);
function terms(label,a,b){return '<tr><th>'+label+'</th><td>'+signed(a)+'</td><td class="gold">'+signed(b)+'</td><td>'+signed(b-a)+'</td></tr>'}
let game,selected,flip=false,horizon=0;
const historyFens=[];
function pieceSquare(cells){
 const endgame=cells.filter(Boolean).length<14;
 return cells.reduce((sum,p,i)=>{
   if(!p)return sum;
   const white=p.color==='w',rank=white?7-(i>>3):i>>3;
   const center=14-Math.abs(2*(i%8)-7)-Math.abs(2*rank-7);
   const cp={p:100+2*rank*rank+center,n:320+5*center,b:330+2*center,
             r:500+(rank===6?20:0),q:900,k:(endgame?4:-3)*center};
   return sum+(white?1:-1)*cp[p.type];
 },0);
}
function conceptRows(now,future,detailed){
 return names.map((name,i)=>'<tr><th>'+name+'</th>'+[...now.values[i],...future.values[i]].map((v,j)=>
   '<td class="'+(j>1?'gold':'')+'">'+v.toFixed(detailed&&i===0?2:1)+'<span><i style="width:'+100*clip(v/(i===0?40:100))+'%"></i></span></td>').join('')+'</tr>').join('');
}
function compare(cells,side,h){
 const z=embed(cells,side,v1);
 const now=read(z,side,v1),future=read(forecast(z,h,v1pred),side,v1);
 const pst=pieceSquare(cells),blend=Math.trunc((now.total+pst)/2);
 $('v1h').textContent='+'+h+' plies';
 $('v1label').textContent='Forecast · +'+h;
 $('neural').textContent=signed(now.total);
 $('neuralFuture').textContent=signed(future.total);
 $('rules').textContent=signed(pst);
 $('blend').textContent=signed(blend);
 $('formula').textContent='('+signed(now.total)+' '+(pst<0?'−':'+')+' '+Math.abs(pst)+') ÷ 2 → '+signed(blend)+' cp, truncated toward zero.';
 $('v1values').innerHTML=conceptRows(now,future,false);
}
function render(){
 const side=Number(game.turn()==='b'),cells=game.board().flat(),moves=game.moves({verbose:true});
 const captures=moves.filter(m=>m.captured).length;
 const auto=game.isCheck()||moves.some(m=>m.promotion)||captures>=4?4:captures?6:8;
 const h=horizon||auto;
 const ply=(game.moveNumber()-1)*2+side;
 $('fen').value=game.fen();$('error').textContent='';
 $('turn').textContent=game.isCheckmate()?'Checkmate':game.isDraw()?'Draw':(side?'Black':'White')+' to move'+(game.isCheck()?' · Check':'');
 $('ply').textContent='Ply '+ply;
 $('undo').disabled=!historyFens.length;
 $('board').replaceChildren();
 for(let i=0;i<64;i++){
   const n=flip?63-i:i, p=cells[n],sq='abcdefgh'[n%8]+(8-(n>>3));
   const btn=document.createElement('button');
   const choices=moves.filter(m=>m.from===selected&&m.to===sq);
   btn.className='sq'+(((i>>3)+i)%2?' dark':'')+(selected===sq?' on':'')+(choices.length?' target':'');
   btn.setAttribute('aria-label',sq+(p?' '+(p.color==='w'?'White ':'Black ')+({p:'pawn',n:'knight',b:'bishop',r:'rook',q:'queen',k:'king'})[p.type]:' empty'));
   btn.innerHTML=(p?pieces[p.color+p.type.toUpperCase()]:'')+'<span></span>'+(i%8?'':'<i>'+sq[1]+'</i>')+(i<56?'':'<b>'+sq[0]+'</b>');
   btn.onclick=()=>{
     if(choices.length){
       historyFens.push(game.fen());
       game.move(choices.find(m=>!m.promotion||m.promotion===$('promote').value).san);
       $('examples').value='custom';selected=null;
     }else selected=selected!==sq&&p&&p.color===game.turn()?sq:null;
     render();
   };
   $('board').append(btn);
 }
 for(const btn of $('horizons').children)btn.setAttribute('aria-pressed',String(Number(btn.dataset.h)===horizon));
 $('rule').textContent=game.isGameOver()?'Game over. Scores show network outputs only.':
   'Ply '+ply+' → '+(ply+h)+' · '+(horizon?'Manual selection. The engine would choose '+auto+' plies.':'Automatic · '+h+' plies.');
 const z=embed(cells,side), now=read(z,side), future=read(forecast(z,h),side);
 $('current').textContent=signed(now.total/100,2);$('projected').textContent=signed(future.total/100,2);
 $('delta').textContent=signed((future.total-now.total)/100,2);
 $('future').textContent='+'+h+' plies';$('forecastLabel').textContent='Forecast · +'+h;
 $('values').innerHTML=conceptRows(now,future,true);
 compare(cells,side,h);
 $('parts').innerHTML=names.map((n,i)=>terms(n,now.parts[i],future.parts[i])).join('');
 $('total').innerHTML=terms('Total',now.total,future.total);
}
function load(fen){
 try{game=new Chess(fen)}catch{ $('error').textContent='Check the FEN. Include a king for each side and a valid side to move.';return }
 historyFens.length=0;selected=null;render();
}
$('load').onsubmit=e=>{e.preventDefault();$('examples').value='custom';load($('fen').value.trim())};
$('examples').onchange=e=>load(samples[e.target.value]);
$('horizons').onclick=e=>{if(e.target.dataset.h){horizon=Number(e.target.dataset.h);render()}};
$('undo').onclick=()=>{if(historyFens.length){game=new Chess(historyFens.pop());selected=null;render()}};
$('flip').onclick=()=>{flip=!flip;render()};
load(samples.french);
</script>
</html>
"""


def build(model=MODEL, out=OUT):
    model_blob = model.read_bytes()
    pred_blob = Path(str(model)+".pred").read_bytes()
    v1 = PUBLISHED.read_bytes()
    v1pred = Path(str(PUBLISHED)+".pred").read_bytes()
    if not (len(model_blob) == len(v1) == 4*201481 and len(pred_blob) == len(v1pred) == 4*3*66112):
        raise ValueError("Expected an NNUE with three 512→64→512 predictors")
    modules=ROOT/"node_modules"
    assets={
        "LOGO":b64encode((ROOT/"public/jepafish.png").read_bytes()).decode(),
        "MODEL":b64encode(model_blob).decode(),
        "PRED":b64encode(pred_blob).decode(),
        "HASH":sha256(model_blob).hexdigest(),
        "PREDHASH":sha256(pred_blob).hexdigest(),
        "V1":b64encode(v1).decode(),
        "V1PRED":b64encode(v1pred).decode(),
        "V1HASH":sha256(v1).hexdigest(),
        "V1PREDHASH":sha256(v1pred).hexdigest(),
        "CHESS":(modules/"chess.js/dist/cjs/chess.js").read_text(encoding="utf8").split("//# sourceMappingURL")[0],
        "PIECES":subprocess.check_output(["node","--input-type=module","-e",PIECES],cwd=ROOT,text=True),
        "LICENSES":escape("\n\n".join(name+"\n"+(modules/name/"LICENSE").read_text(encoding="utf8") for name in ("chess.js","react-chessboard"))),
    }
    page=HTML
    for key,value in assets.items():
        page=page.replace("@"+key+"@", value)
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_text(page,encoding="utf8")
    print(out,out.stat().st_size)


if __name__=="__main__":
    build()
