"""Build JEPAfish's offline viewer from the trained named CNN and validation rows."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
import os
import subprocess

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
if __package__:
    from .first_explorer import PIECES, ROOT
else:
    from first_explorer import PIECES, ROOT

MODEL = ROOT / "models/conv-wide/named.jpc"
PRED = MODEL.with_suffix(".predictor")
OUT = ROOT / "runs/wide/Concepts.html"


def load(path, shapes, magic=b""):
    data = path.read_bytes()
    assert data.startswith(magic)
    v = np.frombuffer(data, dtype="<f4", offset=len(magic))
    assert np.isfinite(v).all()
    for shape in shapes:
        k = np.prod(shape)
        yield v[:k].reshape(shape)
        v = v[k:]
    assert not v.size


def positions():
    with np.load(ROOT / "data/shard000.npz") as shard:
        x, y, valid = (shard[k] for k in ("x", "y", "valid"))
    # Stratify by piece count and turn, without selecting on model error.
    count = (x != 768).sum(1)
    rows = []
    rng = np.random.default_rng(241)
    for lo, hi in [(30, 32), (26, 29), (22, 25), (16, 21), (10, 15), (3, 9)]:
        for color in range(2):
            choices = valid[(count[valid] >= lo) & (count[valid] <= hi) & (y[valid, 9] == color)]
            rows.append(rng.choice(choices))
    rows = np.array(rows)
    assert (y[rows, 9] == y[rows + 4, 9]).all()
    black = y[rows, 9].astype(int)
    grid = np.zeros((len(rows), 12, 8, 8), np.float32)
    for i, row in enumerate(rows):
        for v in x[row]:
            if v != 768:
                grid[i, (int(v)//64 + 6*black[i]) % 12, (int(v)%64 >> 3) ^ (7*black[i]), int(v)%8] = 1

    w1,b1,w2,b2,w3,b3,dense,b4,head,bias = load(MODEL,
        [(16,12,3,3),(16,),(86,16,3,3),(86,),(22,86),(22,),(544,352),(544,),(9,544),(9,)], b"JPWIDE02")
    np.testing.assert_array_equal(head[1:], np.eye(544, dtype=np.float32)[-8:])
    assert not bias[1:].any()

    def conv(z, w, b, stride):
        padded = np.pad(z, ((0,0),(0,0),(1,1),(1,1)))
        p = np.lib.stride_tricks.sliding_window_view(padded,(3,3),axis=(2,3))
        v = np.einsum("bcyxij,ocij->boyx",p[:,:,::stride,::stride],w,optimize=True)
        return np.maximum(v+b[None,:,None,None],0)

    z = conv(conv(grid,w1,b1,1),w2,b2,2)
    z = np.maximum(np.einsum("bcij,oc->boij",z,w3)+b3[None,:,None,None],0)
    z = np.clip(z.reshape(len(rows),352) @ dense.T + b4,0,1)
    a,b,c,d = load(PRED,[(64,544),(64,),(544,64),(544,)])
    pred = np.clip(z + (np.maximum(z @ a.T + b,0) @ c.T + d),0,1)
    values = []
    for i, row in enumerate(rows):
        side = int(black[i])
        sign = 1 - 2*side
        order = np.arange(8)^side
        parts = sign*100*z[i].astype(float)*head[0]
        total = float(parts.sum() + sign*100*float(bias[0]))
        assert abs(total - sign*100*(z[i] @ head[0]+bias[0])) < .01
        series = np.column_stack((y[row,1:9],z[i,-8:][order],pred[i,-8:][order],y[row+4,1:9]))
        series *= np.repeat([40,100,100,100],2)[:,None]
        values.append(dict(index=int(row),turn=["White","Black"][side],pieces=int(count[row]),
            boards=[x[k][x[k]!=768].tolist() for k in (row,row+4)], values=series.tolist(),
            terms=parts[-8:][order].tolist(),latent=float(parts[:512].sum()),free=float(parts[512:536].sum()),
            bias=sign*100*float(bias[0]),total=total))
    return values


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>JEPAfish · Concept explorer</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#141311;color:#fff8ec;font:14px/1.5 'Segoe UI',Arial,sans-serif;font-variant-numeric:tabular-nums;--tan:#f3c785;--dim:#c2b9aa;--line:#443c31}
header,main,footer{width:min(1140px,95%);margin:auto}header,nav,.row{display:flex;align-items:center;gap:10px}
header,.row{justify-content:space-between}header{padding:18px 0;flex-wrap:wrap}header img{width:54px}h1,h2,p{margin:0}h1{font-size:23px;line-height:1.15;letter-spacing:-.6px}h2{font-size:17px}
small{font-size:11px;text-transform:uppercase;letter-spacing:1.2px;font-weight:650;color:var(--tan)}
button,select{background:#302a23;color:inherit;border:1px solid #55493b;border-radius:6px;font:inherit;font-weight:600;padding:8px 12px;cursor:pointer}
button:hover,select:hover{border-color:var(--tan)}:focus-visible{outline:2px solid #80cdd0}
main{display:grid;grid-template-columns:1fr 1.1fr;gap:14px;align-items:start}section{background:#201d19;border:1px solid #3c342d;padding:19px;border-radius:12px;min-width:0}
.boards{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0 8px}
.board{display:grid;grid-template-columns:repeat(8,1fr);margin-top:6px;border-radius:5px;overflow:hidden}
.cell{display:grid;place-items:center;background:#efdcbb;aspect-ratio:1;position:relative}
.dark{background:#966e4f}.changed:before{content:"";position:absolute;inset:0;background:#f6be39ab}
.cell svg{width:95%;height:95%;position:absolute}p,footer{color:var(--dim);font-size:13px}
table{width:100%;border-collapse:collapse;text-align:right;margin:9px 0 13px}td,th{padding:7px 5px;border-bottom:1px solid var(--line)}
th:first-child{text-align:left;padding-left:0}td:last-child{padding-right:0}th{font-weight:600}thead{font-size:12px;color:var(--dim)}
#concepts td{padding:12px 5px}#concepts td:nth-last-child(2),.gold{color:var(--tan)}
td span{display:block;height:3px;background:#474038;border-radius:4px;margin-top:4px;overflow:hidden}td i{display:block;height:100%;background:#cec4b3}
td:nth-last-child(2) i{background:var(--tan)}.side{text-align:left;color:var(--dim);font-size:12px}
.sum{color:var(--tan);font-size:17px;font-weight:650}.gap{margin-top:17px}.note{margin-top:14px;padding:12px;background:#312a21;border-left:3px solid var(--tan)}
footer{padding:18px 0 24px}summary{cursor:pointer;color:var(--tan)}pre{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:950px){main{grid-template-columns:1fr}main,header,footer{max-width:640px}nav{width:100%}select{flex:1 1 0;width:0;min-width:0}}
@media(max-width:540px){nav{gap:6px}section{padding:11px}th,td,#concepts td{padding:8px 2px;font-size:11px}h2{font-size:15px}small{font-size:10px}button,select{padding:7px 8px}.boards{gap:8px}}
</style>
<header><div class="row"><img alt="" src="data:image/png;base64,@LOGO@"><div><small>JEPAfish · Research</small><h1>Concept explorer</h1></div></div>
<nav aria-label="Position selection"><button id="prev" aria-label="Previous position">←</button><select id="pick" aria-label="Validation position"></select><button id="next" aria-label="Next position">→</button></nav></header>
<main><section>
<div class="row"><h2 id="turn" aria-live="polite"></h2><button id="flip">Flip boards</button></div>
<div class="boards"><div><small>Current position</small><div class="board" id="now"></div></div>
<div><small>Recorded · +4 plies</small><div class="board" id="later"></div></div></div>
<p>Gold squares show what changed in the recorded game. The model forecasts concept values from the first board alone.</p>
<div class="row gap"><h2>Neural evaluation</h2><strong class="sum" id="total"></strong></div>
<p>Before the rules blend and search. Positive centipawns favor White.</p>
<table aria-label="Neural contributions in centipawns"><thead><tr><th>Concept</th><th>White</th><th>Black</th><th>Net cp</th></tr></thead><tbody id="parts"></tbody></table>
<p>Each channel contributes its activation multiplied by its learned weight. The signs reflect White’s perspective. Other channels can encode some of the same information.</p>
</section><section>
<div class="row"><h2>Position and forecast</h2><small>4 plies · 2 moves each</small></div>
<table id="concepts" aria-label="Measured and predicted concept values"><thead><tr><th>Concept</th><th class="side">Side</th><th>Exact<br>now</th><th>CNN<br>now</th><th class="gold">JEPA<br>+4</th><th>Actual<br>+4</th></tr></thead><tbody id="values"></tbody></table>
<p>Material is measured in pawns. Space, activity and king safety use a 0–100 scale. The exact columns use deterministic rules. The CNN estimates the same quantities in its final eight channels.</p>
<p class="note" id="note"></p>
<p class="gap">The playing engine uses the current representation. The four-ply forecast runs offline for this comparison.</p>
<h2 class="gap">Which units change moves?</h2>
<p>Across @COUNT@ opening positions, we replaced one group’s contribution with its training average. Each search had a 1,000-node limit.</p>
<table aria-label="Changes to best move"><tbody>
<tr><th>8 named units</th><td>@NAMED@ moves changed</td></tr>
<tr><th>24 new latent units</th><td>@FREE@ moves changed</td></tr>
</tbody></table>
<p>The groups differ in size and may encode similar information. Changing a move can help or hurt.</p>
</section></main>
<footer><details><summary>Model and sample details</summary>
<p>These 12 validation positions span six piece-count ranges with both sides to move. The 544-channel model feeds a single linear value output. Its last eight channels have explicit concept targets. The first 536 have no assigned concepts. They include the 512 original slots and 24 additional slots. All train together. Displayed scores are rounded.</p>
<pre id="source"></pre><pre>@META@</pre></details>
<details><summary>Piece artwork and license</summary><pre>@LICENSE@</pre></details></footer>
<script>
const rows=@ROWS@, pieces=@PIECES@;
const $=s=>document.getElementById(s), names=['Material','Space','Activity','King safety'];
const signed=x=>(x>=.005?'+':'')+x.toFixed(2);
let flipped=false;
function board(ids){const a=Array(64).fill('');for(const p of ids)a[p%64]=(p<384?'w':'b')+'PNBRQK'[Math.floor(p/64)%6];return a}
function render(){
 const r=rows[Number($('pick').value)], boards=r.boards.map(board);
 $('turn').textContent=r.turn+' to move';
 $('source').textContent='Validation shard 000 · row '+r.index+' → '+(r.index+4);
 for(const [t,id] of ['now','later'].entries()){
  $(id).innerHTML=Array.from({length:64},(_,i)=>{
   const sq=i^(flipped?7:56),dark=(i%8+Math.floor(i/8))%2;
   return '<div class="cell'+(dark?' dark':'')+(boards[0][sq]!==boards[1][sq]?' changed':'')+'">'+(pieces[boards[t][sq]]||'')+'</div>';
  }).join('');
 }
 $('total').textContent=signed(r.total)+' cp';
 const part=(label,x)=>'<tr><th colspan="3">'+label+'</th><td>'+signed(x)+'</td></tr>';
 const sum=r.terms.reduce((a,b)=>a+b,0);
 $('parts').innerHTML=names.map((name,i)=>'<tr><th>'+name+'</th>'+[r.terms[2*i],r.terms[2*i+1],r.terms[2*i]+r.terms[2*i+1]].map(x=>'<td>'+signed(x)+'</td>').join('')+'</tr>').join('')
   +part('8 named units · subtotal',sum)+part('24 new latent units',r.free)+part('512 other latent units',r.latent)+part('Learned bias',r.bias);
 $('values').innerHTML=r.values.map((v,i)=>'<tr>'+((i%2)?'':'<th rowspan="2">'+names[i/2]+'</th>')+'<td class="side">'+(i%2?'Black':'White')+'</td>'+v.map(x=>'<td>'+x.toFixed(2)+'<span><i style="width:'+Math.min(100,x*(i<2?2.5:1))+'%"></i></span></td>').join('')+'</tr>').join('');
 const delta=r.values.map((v,i)=>Math.abs(v[2]-v[3])/(i<2?40:100)),k=delta.indexOf(Math.max(...delta));
 const v=r.values[k];
 $('note').textContent='Largest forecast error on the normalized scale · '+(k%2?'Black':'White')+' '+names[Math.floor(k/2)].toLowerCase()+'. JEPA predicted '+v[2].toFixed(2)+' and the recorded value was '+v[3].toFixed(2)+'.';
}
$('pick').innerHTML=rows.map((r,i)=>'<option value="'+i+'">'+(i+1)+' / 12 · '+r.pieces+' pieces · '+r.turn+'</option>').join('');
function step(d){$('pick').value=(Number($('pick').value)+d+rows.length)%rows.length;render()}
$('pick').onchange=render;$('next').onclick=()=>step(1);$('prev').onclick=()=>step(-1);$('flip').onclick=()=>{flipped=!flipped;render()};
document.onkeydown=e=>{if(e.target.tagName!=='SELECT'&&['ArrowRight','ArrowLeft'].includes(e.key))step(e.key==='ArrowRight'?1:-1)};
render();
</script></html>"""


def build():
    rows = positions()
    pieces = subprocess.check_output(["node","--input-type=module","-e",PIECES],cwd=ROOT,text=True)
    moves=json.loads((OUT.parent/"moves.json").read_bytes())
    assert moves["model_sha256"]==sha256(MODEL.read_bytes()).hexdigest() and moves["nodes"]==1000
    assets = dict(COUNT=str(moves["positions"]), NAMED=str(moves["changed_moves"]["named8"]),
        FREE=str(moves["changed_moves"]["free24"]), ROWS=json.dumps(rows,allow_nan=False,separators=(",",":")),PIECES=pieces,
        LOGO=b64encode((ROOT/"public/jepafish.png").read_bytes()).decode(),
        LICENSE=escape((ROOT/"node_modules/react-chessboard/LICENSE").read_text(encoding="utf8")),
        META="\n".join(p.name+" SHA-256 "+sha256(p.read_bytes()).hexdigest() for p in [MODEL,PRED]))
    page=PAGE
    for key, value in assets.items():
        page=page.replace("@"+key+"@",value)
    OUT.parent.mkdir(exist_ok=True,parents=True)
    OUT.write_text(page,encoding="utf8")
    print(OUT, OUT.stat().st_size)


if __name__=="__main__":
    build()
