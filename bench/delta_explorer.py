"""Replay twelve recorded six-ply validation examples with the actual Delta6 policy."""
from hashlib import sha256
from base64 import b64encode
from html import escape
from pathlib import Path
import json
import subprocess
import sys

import chess
import numpy as np

if __package__:
    from .first_explorer import HTML, PIECES, ROOT
else:
    from first_explorer import HTML, PIECES, ROOT

sys.path.insert(0, str(ROOT))
from training.prepare import ANNOTATION, encode

MODEL = ROOT/"models/scale/delta6.nnue"
OUT = ROOT/"runs/scale/Forecast.html"


def infer(b, features, net, policy):
    z = []
    for black in (not b.turn, b.turn):
        a = net[196608:196864].copy()
        for i in sorted((n for n in features if n < 768), key=lambda n:n%64):
            row = ((i+384)%768)^56 if black else i
            a += net[row*256:(row+1)*256]
        z.append(a.clip(0,1))
    hidden = np.maximum(0,policy[:16384].reshape(32,512)@np.concatenate(z)+policy[16384:16416])
    delta = policy[16416:16672].reshape(8,32)@hidden+policy[16672:16680]
    logits = policy[16680:17704].reshape(128,8)@delta+policy[17704:]
    flip = 0 if b.turn else 56
    ranking = []
    for m in b.legal_moves:
        if b.is_capture(m) or m.promotion:
            continue
        score = logits[m.from_square^flip]+logits[64+(m.to_square^flip)]
        ranking.append([b.san(m), int(np.clip(3000+400*float(score),0,9500))])
    return delta, sorted(ranking,key=lambda z:(-z[1],z[0]))[:5]


def examples(meta):
    weights = []
    for file, checksum in meta["sha256"].items():
        path = MODEL.parent/file
        assert sha256(path.read_bytes()).hexdigest()==checksum
    net = np.fromfile(MODEL,"<f4")
    policy = np.fromfile(str(MODEL)+".policy","<f4")
    assert len(policy)==17832 and len(net)==201481
    with np.load(ROOT/"data/shard000.npz") as data:
        x,y,ids = data["x"], data["y"], data["valid"]
    starts=np.r_[0,ids[1:][np.diff(ids)>1],len(x)]
    assert len(starts)==501
    with (ROOT/"data/lines.txt").open(encoding="utf8") as f:
        lines = [next(f) for _ in range(500)]
    rows=[]
    for j in range(12):
        # Evenly separated games. Select a timestamp without consulting forecasts or outcomes.
        for game in range(j*41,(j+1)*41):
            lo,hi=map(int, starts[game:game+2])
            moves=ANNOTATION.findall(lines[game])
            if hi-lo!=len(moves)-5 or hi-lo<18:
                continue
            t=min(14+5*(j%7),hi-lo-5)
            t-=(t-j)%2
            b=chess.Board()
            for san,_ in moves[:t]:
                b.push_san(san)
            if b.is_check() or b.is_game_over():
                continue
            idx=lo+t-6
            assert idx in ids and idx+2 in ids and idx+6<hi
            positions, sanline=[],[]
            for k in range(7):
                features,labels=encode(b)
                np.testing.assert_array_equal(features,x[idx+k])
                np.testing.assert_allclose(labels,y[idx+k,1:9],atol=1e-6)
                assert int(not b.turn)==int(y[idx+k,9])
                if not k:
                    delta,ranking=infer(b,features,net,policy)
                    weights.append(delta)
                    fen=b.fen()
                    if not b.turn:
                        delta=delta.reshape(4,2)[:,::-1].ravel()
                positions.append(b.fen())
                if k<6:
                    move=b.parse_san(moves[t+k][0])
                    sanline.append(b.san(move))
                    b.push(move)
            scale=np.repeat(meta["units"],2)
            rows.append(dict(game=game+1,index=idx,ply=t,fen=fen,positions=positions,moves=sanline,
                             now=(y[idx,1:9]*scale).tolist(),later=(y[idx+6,1:9]*scale).tolist(),
                             predicted=(delta*scale).tolist(),ranking=ranking))
            break
    assert len(rows)==12
    exe=ROOT/"engine/jepa-delta.exe"
    if exe.exists():
        cmds=[f"setoption name Model value {MODEL}", "setoption name Mode value policy"]
        for row in rows:
            cmds.extend(["position fen "+row["fen"],"go nodes 150","ucinewgame"])
        text=subprocess.run([exe],input="\n".join(cmds+["quit",""]),text=True,capture_output=True,check=True).stdout
        native=[json.loads(s[17:])["policyDelta"] for s in text.splitlines() if s.startswith("info string jepa ")]
        np.testing.assert_allclose(native,weights,atol=1e-5)
        print("Native delta max error",np.max(np.abs(np.array(native)-weights)))
    return rows


PAGE = r"""
.boards{display:grid;grid-template-columns:1fr .78fr;gap:15px;margin:13px 0;align-items:start}
.chess{display:grid;grid-template-columns:repeat(8,1fr);overflow:hidden;border-radius:5px;margin-top:7px}
.moves{display:flex;flex-wrap:wrap;gap:5px;margin:10px 0}
.moves button{font-size:12px;padding:5px 8px}
.moves button.done{border-color:var(--gold)}
.row h2,.gold{color:var(--gold)}
.quiet{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
.quiet div{flex:1;background:#2e2821;padding:6px 4px;text-align:center;border-radius:4px}
.quiet b{display:block;color:var(--gold)}
.quiet small{letter-spacing:0}
.hint strong{color:#fff0da}
table:first-of-type th:first-child{width:27%}
td,th{padding-block:8px}
tbody tr:nth-child(even){background:#25221e}
td:nth-child(3){color:var(--gold)}
td:nth-child(4){color:#a9d9d6}
tbody th small{font-weight:400;display:block;text-transform:none;letter-spacing:0}
.switch{display:flex;gap:6px}
.switch button{padding:6px 10px}
@media(max-width:510px){.boards{gap:6px}.boards small{font-size:9px;letter-spacing:0}.switch button{padding:4px}h1{font-size:15px}}
</style>
<header>
 <div class="left"><img alt="" src="data:image/png;base64,@LOGO@"><div><div class="eyebrow">JEPAfish · Research</div><h1>Six-ply forecast</h1></div></div>
 <div class="switch"><button id="prev" aria-label="Previous position">‹</button><select id="picker" aria-label="Validation position"></select><button id="next" aria-label="Next position">›</button></div>
</header>
<main>
 <section>
  <div class="row"><h2 id="turn"></h2><small id="index"></small></div>
  <div class="boards">
   <div><small id="left"></small><div id="now" class="chess"></div></div>
   <div><small id="right"></small><div id="then" class="chess"></div></div>
  </div>
  <h2>Recorded continuation</h2>
  <div id="line" class="moves"></div>
  <p class="hint">Select a recorded move to replay it on the small board. The model sees only the starting position. Its forecast always covers all six plies.</p>
  <h2 class="sep">Quiet move priorities</h2><div id="quiet" class="quiet"></div>
  <p class="hint">These bonuses help alpha-beta decide which quiet moves to search first. They are ordering points. The recorded game can follow a different line.</p>
  <details class="sep"><summary>Starting FEN and source</summary><pre id="source"></pre></details>
 </section>
 <section>
  <div class="row"><h2>What changes in six plies?</h2><small id="interval"></small></div>
  <p class="hint">Read each side separately. Gold shows the predicted change. Blue shows the change measured in the recorded game.</p>
  <table><thead><tr><th>Concept</th><th>Now</th><th class="gold">Pred. Δ</th><th>Actual Δ</th><th>Miss</th></tr></thead><tbody id="values"></tbody></table>
  <p class="hint" id="highlight"></p>
  <p class="hint">Material is in pawns. Space, activity and king safety are in points on a 0–100 scale. Miss is the absolute difference, calculated before rounding.</p>
 </section>
</main>
<footer>
 <details><summary>What the predictor does</summary><p>A frozen JEPAfish encoder produces 512 numbers. A 32-unit layer predicts eight signed concept changes from the current board. Training used measured changes over six plies. A separate decoder learned to score starting and destination squares using only those eight predicted changes.</p>
 <p>The small board shows the actual recorded continuation. The network predicts concept changes rather than a unique board. This offline viewer shows precomputed forecasts and move priorities before search. In the engine, alpha-beta searches legal lines and chooses a move. Search history and cached results can also affect ordering.</p>
 <p>These twelve examples come from different validation games in shard 000. The generator checks each of the seven boards against the original game and the stored data. The examples illustrate the calculation and are too few to estimate overall accuracy.</p>
 <pre>@HASHES@</pre></details>
 <details><summary>Third-party notices</summary><pre>@LICENSE@</pre></details>
</footer>
<script>
const data=@ROWS@,pieces=@PIECES@,$=id=>document.getElementById(id);
const names=['Material','Space','Activity','King safety'];
let i=0;
function draw(id,fen){
 const cells=fen.split(' ')[0].replaceAll('/','').replace(/[1-8]/g,n=>' '.repeat(Number(n)));
 $(id).innerHTML=[...cells].map((c,j)=>'<div class="sq'+(((j>>3)+j)%2?' dark':'')+'">'+(c===' '?'':pieces[(c===c.toUpperCase()?'w':'b')+c.toUpperCase()])+'</div>').join('');
 $(id).setAttribute('aria-label',fen);
}
const num=x=>(Math.abs(x)<.005?0:x).toFixed(2);
const signed=x=>(x>=.005?'+':'')+num(x);
function replay(k){
 const a=data[i];draw('then',a.positions[k]);
 $('right').textContent='Recorded · +'+k;
 [...$('line').children].forEach((btn,n)=>{btn.setAttribute('aria-pressed',String(n===k));btn.classList.toggle('done',n<k)});
}
function render(index){
 i=(index+data.length)%data.length;
 $('picker').value=i;
 const a=data[i],t=a.ply;
 $('turn').textContent=(t%2?'Black':'White')+' to move';
 $('index').textContent='Game '+a.game;
 $('interval').textContent='Ply '+t+' → '+(t+6);
 $('left').textContent='Current · ply '+t;
 $('source').textContent=a.fen+'\nValidation shard 000 · rows '+a.index+'–'+(a.index+6);
 draw('now',a.fen);$('line').replaceChildren();
 ['Start',...a.moves].forEach((m,k)=>{
   let btn=document.createElement('button'),p=t+k-1;
   btn.textContent=k===0?m:(p%2?(k===1?Math.floor(p/2+1)+'... ':''):Math.floor(p/2+1)+'. ')+m;
   btn.onclick=()=>replay(k);$('line').append(btn);
 });replay(6);
 $('quiet').innerHTML=a.ranking.map(([m,n])=>'<div><b>'+m+'</b><small>'+n+'</small></div>').join('');
 const err=a.predicted.map((p,j)=>Math.abs(p-(a.later[j]-a.now[j])));
 $('values').innerHTML=a.now.map((v,j)=>'<tr><th>'+names[j>>1]+'<small>'+(j%2?'Black':'White')+'</small></th><td>'+num(v)+'</td><td>'+signed(a.predicted[j])+'</td><td>'+signed(a.later[j]-v)+'</td><td>'+num(err[j])+'</td></tr>').join('');
 const improved=err.filter((e,j)=>e<Math.abs(a.later[j]-a.now[j])).length;
 $('highlight').innerHTML='On this position the forecast beat a prediction of no change on <strong>'+improved+' of 8</strong> measurements.';
}
data.forEach((a,n)=>$('picker').add(new Option('Example '+(n+1),n)));
$('prev').onclick=()=>render(i-1);$('next').onclick=()=>render(i+1);$('picker').onchange=e=>render(Number(e.target.value));render(0);
</script>
</html>
"""


def build():
    meta=json.loads(MODEL.with_suffix(".json").read_bytes())
    page=HTML[:HTML.index("</style>")].replace("JEPA-first · Position explorer","JEPAfish · Six-ply forecast")+PAGE
    page=page.replace("@LOGO@",b64encode((ROOT/"public/jepafish.png").read_bytes()).decode())
    page=page.replace("@HASHES@",escape(json.dumps(meta["sha256"],indent=2)))
    page=page.replace("@LICENSE@",escape((ROOT/"node_modules/react-chessboard/LICENSE").read_text(encoding="utf8")))
    page=page.replace("@ROWS@",json.dumps(examples(meta),allow_nan=False))
    page=page.replace("@PIECES@",subprocess.check_output(["node","--input-type=module","-e",PIECES],cwd=ROOT,text=True))
    OUT.parent.mkdir(exist_ok=True,parents=True)
    OUT.write_text(page,encoding="utf8")
    print(OUT,OUT.stat().st_size)


if __name__ == "__main__":
    build()
