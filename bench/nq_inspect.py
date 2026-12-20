"""Offline 520 inspector with a FEN field, exact labels and model-vs-rule comparisons."""
import argparse
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
import sys

import chess
import numpy as np

if __package__:
    from .first_explorer import ROOT, PIECES
    from .ten_inspect import extra, examples, encode, NAMES as ORIGINAL, RULES as TEXT
else:
    from first_explorer import ROOT, PIECES
    from ten_inspect import extra, examples, encode, NAMES as ORIGINAL, RULES as TEXT

MODEL=ROOT/"models/named/structure-nq.nnue"
OUT=ROOT/"runs/single/Pieces.html"
SCALES=[40,100,100,100,100,100,100,16,1,2]


def samples():
    b=chess.Board()
    for m in "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7 Qd2 O-O O-O-O Nbd7 g4 b5 g5 Nh5".split():
        b.push_san(m)
    yield "Sicilian · Opposite castles",b
    yield from examples()


CORE=r"""
const {Chess}=(()=>{const exports={};@CHESS@
return exports})();
const weights=new Float32Array(Uint8Array.from(atob('@WEIGHTS@'),c=>c.charCodeAt(0)).buffer);
const slots=[256,257,258,259,250,251,252,253,254,255],scales=@SCALES@;
const clip=x=>Math.min(1,Math.max(0,x)),file=i=>i%8,rank=i=>i>>3;
const dist=(s,t)=>Math.max(Math.abs(file(s)-file(t)),Math.abs(rank(s)-rank(t)));
const sum=a=>a.reduce((x,y)=>x+y,0);
function features(game){
 const cells=game.board().flat(),squares=[...Array(64).keys()];
 const pieces=cells.flatMap((p,i)=>p?[{s:i^56,t:p.type,c:Number(p.color==='b')}]:[]);
 if (pieces.length>32) throw Error('At most 32 pieces can be encoded.');
 function color(s){const p=cells[s^56];return p?Number(p.color==='b'):-1}
 const own=c=>pieces.filter(p=>p.c===c),type=(c,t)=>own(c).filter(p=>p.t===t).map(p=>p.s);
 const modifier=(c)=>c?-1:1;
 function attacks({s,t,c},u){
    const x=file(u)-file(s),y=rank(u)-rank(s);
    if(s===u)return false;
    if(t==='p')return Math.abs(x)===1&&y===modifier(c);
    if(t==='n')return Math.abs(x*y)===2;
    if(t==='k')return dist(s,u)===1;
    const diag=Math.abs(x)===Math.abs(y),line=!x||!y;
    if(!(diag&&t!=='r'||line&&t!=='b'))return false;
    const step=Math.sign(x)+8*Math.sign(y);
    for(let i=s+step;i!==u;i+=step)if(color(i)!==-1)return false;
    return true;
 }
 const moves=Array(64);
 for(const p of pieces)moves[p.s]=squares.filter(t=>attacks(p,t));
 const attacked=[0,1].map(c=>new Set(own(c).flatMap(p=>moves[p.s])));
 const stats=[0,1].map(c=>{
    const enemy=1-c,pawns=type(c,'p'),foes=type(enemy,'p'),king=type(c,'k')[0];
    const knights=type(c,'n'),queens=type(c,'q'),up=(s,f)=>modifier(c)*(rank(f)-rank(s))>0;
    const files=new Set(pawns.map(file)),enemyFiles=new Set(foes.map(file));
    const free=t=>color(t)!==c;
    const mob=(sources,accept)=>sum(sources.map(s=>moves[s].filter(accept).length));
    const material=sum(own(c).map(p=>({p:1,n:3,b:3,r:5,q:9,k:0})[p.t]));
    const space=100*[...attacked[c]].filter(s=>(s>=32)===(c===0)).length/32;
    const activity=100*clip(mob(own(c).filter(p=>'nbrq'.includes(p.t)).map(p=>p.s),free)/48);
    const shelter=pawns.filter(p=>dist(p,king)===1).length;
    const danger=[...attacked[enemy]].filter(s=>dist(s,king)<=1).length;
    const safety=Math.min(100,Math.max(0,65+11*shelter-16*danger));
    const doubled=pawns.length-files.size;
    const isolated=pawns.filter(s=>!files.has(file(s)-1)&&!files.has(file(s)+1)).length;
    const passed=pawns.filter(s=>!foes.some(f=>Math.abs(file(f)-file(s))<=1&&up(s,f))).length;
    const structure=100*clip(.5+(2*passed-isolated-doubled)/12);
    const exposed=own(c).filter(p=>p.t!=='k'&&attacked[enemy].has(p.s)&&!attacked[c].has(p.s)).length;
    const access=Math.min(2,sum(type(c,'r').map(s=>files.has(file(s))?0:enemyFiles.has(file(s)) ? .5 : 1)));
    const centrality=sum(knights.map(s=>Math.min(file(s),7-file(s),rank(s),7-rank(s))));
    const actual=[material,space,activity,safety,100*clip(centrality/6),100*clip(mob(queens,free)/27),
       structure,exposed,Number(type(c,'b').length>=2),access];
    const ids=pieces.map(p=>64*('pnbrqk'.indexOf(p.t)+6*(p.c^c))+(p.s^(56*c)));
    const pred=slots.map((j,i)=>scales[i]*clip(weights[768*260+j]+sum(ids.map(id=>weights[id*260+j]))));
    return {actual,pred,doubled,isolated,passed};
 });
 return stats;
}
"""

HTML=r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>JEPAfish Arena · Piece inspector</title>
<style>
*{box-sizing:border-box}
body{font:15px/1.5 system-ui;background:#141311;color:#faf4e9;margin:22px auto;width:min(1140px,95vw);font-variant-numeric:tabular-nums}
header,.row,form{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header img{width:60px}h1{font-size:25px;margin:0}
small,strong,summary,thead{color:#f2c385}small{letter-spacing:.13em;font-weight:650}
button,select,input{color:inherit;font:inherit;background:#29261f;padding:8px 13px;border-radius:8px;border:1px solid #655239;cursor:pointer}
input{background:#201e1a;min-width:0;flex:1;cursor:text;font:14px/1.6 monospace}
button:hover:not(:disabled),select:hover{border-color:#f2c385}button:disabled{opacity:.6;cursor:auto}
select{margin-left:auto;max-width:100%}.load{background:#f2c385;font-weight:700;color:#251f15}
form{margin-top:16px}main{display:grid;grid-template-columns:38% minmax(0,1fr);gap:25px;align-items:start;margin:18px 0}
#board{display:grid;grid-template-columns:repeat(8,1fr);border-radius:9px;overflow:hidden;background:#f5dfbb;margin-bottom:9px}
.cell{border:none;border-radius:0;aspect-ratio:1;background:#f5dfbb;position:relative;padding:0;width:100%;display:block}
.cell:focus-visible{outline:3px solid #0a7083;outline-offset:-3px}.dark{background:#b38b60}
.cell svg{position:absolute;left:4%;top:4%;height:92%;width:92%}
.cell small{position:absolute;left:3px;top:1px;color:#47331c;font:bold 10px/1 system-ui}
.cell em{position:absolute;right:3px;bottom:1px;color:#47331c;font:bold 10px/1 system-ui}
.cell.on{background:#edba59}.destination:after{position:absolute;content:"";inset:34%;background:#1a7e67cb;border-radius:100%}
.row{gap:7px}.row strong{margin-right:auto}.row button{padding:6px 10px}
p{color:#c9c1b4;margin:.55rem 0 1rem}article{min-width:0}.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;background:#201e1a;white-space:nowrap}
td,th{border-bottom:1px solid #3b352f;padding:9px 8px;text-align:right}
th:first-child{text-align:left}thead th{font-size:13px}thead tr:first-child th[colspan]{text-align:center}
td:nth-child(3n+2),thead tr:first-child th[colspan]{border-left:1px solid #4d453c}
td:nth-child(3n+2){color:#97dfbf;font-weight:650}td:nth-child(3n+1){color:#b4ada4}
tbody tr:nth-child(-n+3){background:#302820}tbody tr:hover{background:#3a3025}
#pawn{font-size:14px;background:#201e1a;padding:12px 16px;border-radius:9px}
#pawn div{display:flex;justify-content:space-between;align-items:baseline;gap:10px;line-height:1.9}
#pawn b{font-weight:500}#pawn strong{color:#faf4e9}#pawn div:first-child{font-size:14px;color:#f2c385;font-weight:700}
details{padding:13px 16px;background:#211f1b;border-radius:8px;margin-bottom:10px}summary{cursor:pointer}
pre{white-space:pre-wrap}#error{color:#ffb097}.note{font-size:14px;color:#d2c9bc}
@media(max-width:980px){main{grid-template-columns:1fr}aside{max-width:440px;width:100%;margin:auto}article{margin:auto;width:100%}}
@media(max-width:620px){select{margin:0}td,th{padding:9px 5px;font-size:13px}.row{font-size:13px}h1{font-size:22px}header img{width:52px}#pawn{padding:12px}}
@media(max-width:460px){#pawn div{font-size:12px}td,th{padding:8px 3px;font-size:12px}}
</style>
<header><img src="data:image/png;base64,@LOGO@" alt=""><div><small>JEPAFISH ARENA · 520 ACTIVATIONS</small>
<h1>Piece inspector</h1></div><select id="examples" aria-label="Example position">@OPTIONS@<option value="custom" disabled>Custom position</option></select></header>
<form id="load"><label for="fen">FEN</label><input id="fen" spellcheck="false" required><button class="load">Analyze</button></form>
<div role="alert" id="error"></div>
<main><aside><div id="board" aria-label="Board"></div>
<div class="row"><strong id="turn"></strong><button id="undo">Undo</button><button id="flip">Flip board</button></div>
<p class="note">Select a piece, then a destination. Promotions default to queens. All readings update locally after each move.</p>
<div id="pawn"></div>
<p class="note">The pawn score starts at 50. Each passed pawn adds 16⅔ points. Each isolated or extra doubled pawn costs 8⅓. The rule limits the total to 0–100.</p>
</aside>
<article><div class="scroll"><table><thead>
<tr><th>Current position</th><th colspan="3">White</th><th colspan="3">Black</th></tr>
<tr><th>Concept</th><th>Model</th><th>Rule</th><th>Δ</th><th>Model</th><th>Rule</th><th>Δ</th></tr>
</thead><tbody id="values"></tbody></table></div>
<p class="note">The highlighted rows reuse the three former pawn channels. Each Δ is the learned reading minus the exact formula for this board. The first three rows use 0–100 points. They do not add directly to the centipawn evaluation.</p>
<div class="note">@WEAK@</div></article></main>
<details><summary>How the rules work</summary>@RULES@</details>
<details><summary>Model and software details</summary><p>JEPAfish · 48,000 training games · 520 activations · 10 named concepts per side. This diagnostic reads the current position without running a search or a future predictor.</p><pre>@LICENSES@</pre></details>
<script>
@CORE@
const pieces=@PIECES@,names=@NAMES@,examples=@EXAMPLES@,$=id=>document.getElementById(id);
let current,selected=null,flip=false,historyFens=[];
function render(){
 const cells=current.board().flat(),moves=current.moves({verbose:true}),stats=features(current);
 $('fen').value=current.fen();$('undo').disabled=!historyFens.length;$('error').textContent='';
 $('turn').textContent=current.isCheckmate()?'Checkmate':current.isDraw()?'Draw':(current.turn()==='w'?'White':'Black')+' to move'+(current.isCheck()?' · Check':'');
 $('board').replaceChildren();
 for(let i=0;i<64;i++){
   const j=flip?63-i:i,p=cells[j],sq='abcdefgh'[j%8]+(8-(j>>3)),btn=document.createElement('button');
   const legal=moves.filter(m=>m.from===selected&&m.to===sq);
   btn.className='cell'+((i%8+(i>>3))%2?' dark':'')+(sq===selected?' on':'')+(legal.length?' destination':'');
   btn.setAttribute('aria-label',sq+(p?' '+(p.color==='w'?'White ':'Black ')+({p:'pawn',n:'knight',b:'bishop',r:'rook',q:'queen',k:'king'})[p.type]:' empty'));
   btn.innerHTML=(p?pieces[p.color+p.type.toUpperCase()]:'')+(i%8?'':'<small>'+sq[1]+'</small>')+(i<56?'':'<em>'+sq[0]+'</em>');
   btn.onclick=()=>{
     if(legal.length){
       historyFens.push(current.fen());current.move(legal.find(m=>!m.promotion||m.promotion==='q').san);
       selected=null;$('examples').value='custom';
     }else selected=p&&p.color===current.turn()&&sq!==selected?sq:null;
     render();
   };
   $('board').append(btn);
 }
 $('values').innerHTML=[4,5,6,0,1,2,3,7,8,9].map(i=>'<tr><th>'+names[i]+'</th>'+stats.map(({actual,pred})=>{
    const diff=pred[i]-actual[i];
    return '<td>'+pred[i].toFixed(2)+'</td><td>'+actual[i].toFixed(2)+'</td><td>'+(diff>=.005?'+':'')+(Math.abs(diff)<.005?0:diff).toFixed(2)+'</td>';
 }).join('')+'</tr>').join('');
 $('pawn').innerHTML='<div><span>Pawn structure</span><span>Exact counts</span></div>'+stats.map(({passed,isolated,doubled,actual},i)=>
    '<div><b>'+(i?'Black':'White')+'</b><span>'+passed+' passed · '+isolated+' isolated · '+doubled+' doubled</span><strong>'+actual[6].toFixed(1)+'</strong></div>').join('');
}
function load(fen){
 try{
   const next=new Chess(fen);features(next);current=next;
 }catch{
   $('error').textContent='Check the FEN. Include both kings and a valid side to move.';return;
 }
 historyFens=[];selected=null;render();
}
$('load').onsubmit=e=>{e.preventDefault();$('examples').value='custom';load($('fen').value.trim())};
$('examples').onchange=e=>load(examples[e.target.value]);
$('undo').onclick=()=>{if(historyFens.length){current=new Chess(historyFens.pop());selected=null;render()}};
$('flip').onclick=()=>{flip=!flip;render()};
load(examples[0]);
</script></html>
"""

NAMES=ORIGINAL[:4]+("Knight centrality","Queen mobility","Pawn structure")+ORIGINAL[7:]
RULES=TEXT[:4]+(
    "For each knight, count squares to the nearest board edge. Sum those distances and scale to 100 at six.",
    "Count squares attacked by queens outside friendly occupancy. Sum across queens and scale to 100 at 27. Pinned pieces still count.",
    "50 + (2 × passed − isolated − doubled) × 100 / 12, limited to 0–100. "+' '.join(TEXT[4:7]),
)+TEXT[7:]


def core():
    modules=ROOT/"node_modules"
    chess_js=(modules/"chess.js/dist/cjs/chess.js").read_text(encoding="utf8").split("//# sourceMappingURL")[0]
    return CORE.replace("@CHESS@",chess_js).replace("@SCALES@",json.dumps(SCALES)).replace("@WEIGHTS@",b64encode(MODEL.read_bytes()).decode())


def analyze(positions):
    src=core()+"\nconsole.log(JSON.stringify("+json.dumps([b.fen() for b in positions])+".map(f=>features(new Chess(f)))));"
    return json.loads(subprocess.check_output(["node","-"],input=src.encode(),cwd=ROOT))


def verify():
    import torch
    from structure_sweep import extra as labels
    sys.path.insert(0,str(ROOT/"engine"))
    from test_drift import boards
    sample=[b for _,b in samples()]+boards()
    ids=np.array([encode(b)[0] for b in sample])
    both=np.stack([ids,np.where(ids==768,768,((ids+384)%768)^56)],axis=1)
    ref=labels(torch.from_numpy(both),"knight_center","queen_mobility").numpy().reshape(-1,6,2).transpose(0,2,1)
    table=np.fromfile(MODEL,dtype="<f4")[:769*260].reshape(769,260).astype(float)
    z=np.clip(np.vstack((table[:768],np.zeros(260)))[both].sum(2)+table[-1],0,1)
    pred=z[:,:,[256,257,258,259,250,251,252,253,254,255]]*SCALES
    for i,(b,values) in enumerate(zip(sample,analyze(sample),strict=True)):
        exact=np.asarray(encode(b)[1]).reshape(4,2).T*SCALES[:4]
        for c,row in enumerate(values):
            np.testing.assert_allclose(row["actual"][:4],exact[c],atol=1e-5)
            np.testing.assert_allclose(row["actual"][4:],ref[i,c]*SCALES[4:],atol=1e-5)
            np.testing.assert_allclose(row["pred"],pred[i,c],atol=1e-5)
            assert [row[k] for k in ("doubled","isolated","passed")]==extra(b,not c)[:3]
    print("Verified exact formulas, pawn counts and neuron readings for both sides on",len(sample),"positions.")


def page(path,items,meta):
    modules=ROOT/"node_modules"
    rows=meta["named_terms"]
    weak=[]
    for i,(_,x) in enumerate(rows.items()):
        if x["r2"]<0:
            weak.append(f'<p><strong>{NAMES[i]}</strong> · On validation boards this channel returned zero {x["zero_pct"]:.2f}% of the time. Its error exceeded the constant baseline. Prefer the rule reading.</p>')
    assets=dict(
        LOGO=b64encode((ROOT/"public/jepafish.png").read_bytes()).decode(),
        CORE=core(),NAMES=json.dumps(NAMES),
        EXAMPLES=json.dumps([b.fen() for _,b in items]),
        OPTIONS="".join(f'<option value="{i}">{escape(t)}</option>' for i,(t,_) in enumerate(items)),
        RULES="".join(f'<p><strong>{NAMES[i]}</strong> · {RULES[i]}</p>' for i in (4,5,6,0,1,2,3,7,8,9)),
        WEAK="".join(weak),
        PIECES=subprocess.check_output(["node","--input-type=module","-e",PIECES],cwd=ROOT,text=True),
        LICENSES=escape("\n\n".join(k+"\n"+(modules/k/"LICENSE").read_text(encoding="utf8") for k in ("chess.js","react-chessboard"))))
    body=HTML
    for key,value in assets.items():
        body=body.replace("@"+key+"@",value)
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(body,encoding="utf8")
    print(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fen",help="Quoted FEN string to inspect.")
    parser.add_argument("--verify",action="store_true")
    parser.add_argument("--html",type=Path,nargs="?",const=OUT)
    args=parser.parse_args()
    meta=json.loads(MODEL.with_suffix(".json").read_bytes())
    assert sha256(MODEL.read_bytes()).hexdigest()==meta["sha256"]
    assert meta["choices"]==dict(knight="knight_center",queen="queen_mobility")
    if args.verify: verify()
    items=list(samples())
    if args.fen or not (args.verify or args.html):
        b=chess.Board(args.fen or chess.STARTING_FEN)
        if not b.is_valid(): parser.error("Invalid FEN")
        if args.fen: items.insert(0,("Your position",b))
        values=analyze([b])[0]
        print("Concept                White      Rule      Black      Rule")
        for j,n in enumerate(NAMES):
            print(f"{n:<20} {values[0]['pred'][j]:8.3f} {values[0]['actual'][j]:9.3f} {values[1]['pred'][j]:10.3f} {values[1]['actual'][j]:9.3f}")
        for c,row in enumerate(values):
            print(("White","Black")[c],"doubled",row["doubled"],"isolated",row["isolated"],"passed",row["passed"])
    if args.html: page(args.html,items,meta)


if __name__=="__main__": main()
