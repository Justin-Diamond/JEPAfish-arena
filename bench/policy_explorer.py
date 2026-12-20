"""Create a standalone offline comparison of the two quiet-move ordering policies."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import subprocess

if __package__:
    from .first_explorer import HTML, PIECES, ROOT
else:
    from first_explorer import HTML, PIECES, ROOT

MODEL = ROOT / "models/JEPA-policy.nnue"
OUT = ROOT / "runs/policy/JEPA-policy.html"


def shared(start, end):
    """Share Arena styling, legal board controls and the native-order FP32 encoder."""
    i = HTML.index(start)
    return HTML[i:HTML.index(end, i)]


STYLE = r"""
:root{--blue:#a8d9d8}
.board-wrap{position:relative;max-width:100%;margin:14px auto}
#board{margin:0}
#arrow{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
#last{margin-top:12px;color:var(--gold);font-weight:600;min-height:1.5em}
.policies{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:18px 0 8px}
.policy{--accent:var(--gold);min-width:0}
.policy.direct{--accent:var(--blue)}
.policy h2{color:var(--accent)}
.policy small{font-size:10px;letter-spacing:.6px}
.policy .row{margin-bottom:7px}
.option{display:grid;grid-template-columns:20px 1fr auto auto;align-items:center;text-align:left;gap:7px;
 position:relative;margin:6px 0;width:100%;font-size:16px;border-color:var(--line);padding:10px;overflow:hidden}
.option small{letter-spacing:0;font-size:12px}
.option b{font-size:14px;color:var(--accent)}
.option i{font-style:normal;font-size:12px;font-weight:500;color:var(--muted)}
.option:after{content:"";position:absolute;bottom:0;left:0;height:3px;width:var(--bar);background:var(--accent);opacity:.8}
.option.picked,.option:hover,.option:focus-visible{border-color:var(--accent);background:#383127}
.option span{overflow:hidden;text-overflow:ellipsis}
.focusline{padding:10px 12px;margin-top:14px;background:#30291f;border-left:3px solid var(--gold);line-height:1.55}
.compare{border-top:1px solid var(--line);margin-top:16px;padding-top:15px}
#compare table{table-layout:auto}
#compare th:first-child{width:auto}
#compare .row strong{font-size:15px;color:var(--gold)}
#summary b{color:var(--gold)}
#signals tr:first-child{color:var(--gold)}
#signals tr:last-child{color:var(--blue)}
.policy [data-rise="up"]{color:#9adba2}
.policy [data-rise="down"]{color:#f1b39a}
@media(max-width:1020px){.option{padding:9px 7px;gap:4px;grid-template-columns:15px 1fr auto auto}}
@media(max-width:880px){.board-wrap{max-width:340px}}
@media(max-width:520px){
 .policies{gap:8px}
 .option{padding:10px 5px;gap:4px;font-size:13px;grid-template-columns:10px 1fr auto auto}
 .option b{font-size:12px}
 .option small,.option i{font-size:10px}
 .policy h2{font-size:14px}
 .policy .row{display:block}
 .policy .row small{font-size:9px}
 .compare .row{flex-wrap:wrap;gap:5px}
}
"""

PANEL = r"""
  <div id="last" aria-live="polite"></div>
  <p class="hint">Click a ranked move to play it, or select a piece and a destination on the board. Choose a promotion piece before moving a pawn to the last rank.</p>
 </section>
 <section>
  <div class="row"><h2>Quiet move priorities</h2><small id="eligible"></small></div>
  <p class="hint">Higher bonuses move a candidate earlier in the search order. These numbers are ordering points, separate from centipawns and win probabilities.</p>
  <div class="focusline" role="status" id="summary"></div>
  <div id="active">
   <div class="policies">
    <div class="policy">
     <div class="row"><h2>JEPA policy</h2><small>2-ply target</small></div>
     <div id="joint" aria-label="JEPA-trained quiet moves"></div>
    </div>
    <div class="policy direct">
     <div class="row"><h2>Direct policy</h2><small>Move target</small></div>
     <div id="direct" aria-label="Direct quiet moves"></div>
    </div>
   </div>
   <p class="hint">The arrows beside JEPA moves show how many ranks each gained or lost relative to the direct policy, counting all eligible moves.</p>
   <div id="compare" class="compare">
    <div class="row"><h2>Inside the bonus</h2><strong id="chosen"></strong></div>
    <table aria-label="From and to scores for the highlighted move">
     <thead><tr><th>Policy</th><th>From</th><th>To</th><th>Sum</th><th>Bonus</th><th>Rank</th></tr></thead>
     <tbody id="signals"></tbody>
    </table>
    <p id="effect" class="hint"></p>
    <p class="hint">Hover or focus a move to preview it. The engine uses full precision before rounding these displayed logits. Alpha-beta decides what to play after searching legal continuations.</p>
   </div>
  </div>
 </section>
</main>
<footer>
 <details><summary>What did JEPA learn?</summary>
  <p>Both policies use the same frozen 512-number JEPAfish v1 representation and the same recorded next moves. Each predicts one raw score, or logit, per starting square and per destination. The two heads share an architecture and have separately trained weights.</p>
  <p>The JEPA policy also learns to predict how the representation changes over two plies, one move from each side. A linear layer decodes that predicted change into square scores for the first move. The direct policy learns those scores from move labels alone. Comparing their rankings shows the effect of the two training recipes on this position.</p>
  <p>For speed, the last two linear layers are combined at export. Each policy maps 512 inputs through 32 hidden units to 128 scores. The engine needs neither a simulated two-ply continuation nor an explicit 512-number forecast during play. Its value evaluator is unchanged.</p>
 </details>
 <details><summary>Which moves get a bonus?</summary>
  <p>For each legal move that is neither a capture nor a promotion, add the from and to logits. Multiply by 400, add 3,000, bound the result to 0–9,500 and discard the fractional part. Black’s square indices are mirrored vertically for the model. Castling uses the king’s destination during play, although castling examples were excluded from policy training. Checks delivered by a quiet move are eligible.</p>
  <p>These are fresh root priorities. A position in check skips the policy, as does quiescence search. Below the root the policy requires at least three plies of depth remaining. The search also accounts for previous successes, moves from the transposition table and killer moves. The combined history and policy bonus is capped at 13,499. The policy cannot displace those special moves.</p>
  <p>The lists show up to five moves. Equal integer bonuses share a rank and are listed by coordinate. This viewer runs the policies offline and performs no search. The board shows the move under inspection, independent of the engine’s final choice.</p>
  <pre>Base NNUE SHA-256 @HASH@
Policies SHA-256 @PHASH@</pre>
 </details>
 <details><summary>Third-party notices</summary><pre>@LICENSES@</pre></details>
</footer>
"""

INFERENCE = r"""
const policies=decode('@POLICY@');
const sqIndex=s=>8*(Number(s[1])-1)+s.charCodeAt(0)-97;
const fmt=n=>(n<0?'−':'')+Math.abs(n).toFixed(2);
const historyFens=[];
let game,selected,flip=false;

function logits(z,index){
 const k=20640*index,h=new Float32Array(32),y=new Float32Array(128);
 for(let j=0;j<h.length;j++)h[j]=Math.max(0,f(dot(policies,k+512*j,z)+policies[k+16384+j]));
 for(let j=0;j<y.length;j++)y[j]=f(dot(policies,k+16416+32*j,h)+policies[k+20512+j]);
 return y;
}
function measure(y,m,side){
 const a=y[sqIndex(m.from)^(56*side)],b=y[64+(sqIndex(m.to)^(56*side))];
 const sum=f(a+b),bonus=Math.trunc(Math.min(9500,Math.max(0,f(3000+400*sum))));
 return {a,b,sum,bonus};
}
function rankMoves(cells,side,moves){
 const z=embed(cells,side),heads=[logits(z,0),logits(z,1)];
 const items=moves.filter(m=>!m.captured&&!m.promotion).map(m=>({
   m,key:m.from+m.to,score:heads.map(y=>measure(y,m,side))
 }));
 return [0,1].map(i=>{
   const sorted=items.slice().sort((a,b)=>b.score[i].bonus-a.score[i].bonus||a.key.localeCompare(b.key));
   sorted.forEach((row,j)=>{
     const prev=sorted[j-1]?.score[i];
     row.score[i].rank=prev?.bonus===row.score[i].bonus?prev.rank:j+1;
   });
   return sorted;
 });
}
function draw(m,policy){
 const arrow=$('arrow');
 if(selected||!m){arrow.innerHTML='';return}
 const point=s=>{
   const i=sqIndex(s)^(flip?7:56);
   return [i%8+.5,(i>>3)+.5];
 };
 const [x,y]=point(m.from),[u,v]=point(m.to),len=Math.hypot(u-x,v-y);
 const dx=(u-x)/len,dy=(v-y)/len,color=policy?'#78dcd9':'#ffc144';
 arrow.innerHTML='<g transform="translate('+x+' '+y+') rotate('+(Math.atan2(dy,dx)*180/Math.PI)+')" fill="'+color+
  '" stroke="#362515" stroke-width=".03" opacity=".94"><path d="M.18 -.075 H'+(len-.42)+'V-.20 L'+(len-.09)+' 0 L'+
  (len-.42)+' .20 V.075 H.18Z"/></g>';
}
function inspect(item,index,ranked){
 const {m,score,key}=item;
 for(const id of ['joint','direct'])for(const el of $(id).children)el.classList.toggle('picked',el.dataset.key===key);
 $('chosen').textContent=m.san+' · '+m.from+' → '+m.to;
 $('signals').innerHTML=score.map(({a,b,sum,bonus,rank},i)=>'<tr><th>'+(i?'Direct':'JEPA')+'</th><td>'+fmt(a)+
   '</td><td>'+fmt(b)+'</td><td>'+fmt(sum)+'</td><td>'+bonus+'</td><td>#'+rank+'</td></tr>').join('');
 $('effect').textContent=ranked.map((list,i)=>{
   const lead=list[0],target=lead===item?list[1]:lead,prefix=i?'Direct':'JEPA';
   if(!target)return prefix+' has one candidate.';
   const diff=score[i].bonus-target.score[i].bonus;
   if(!diff)return prefix+' ties '+m.san+' with '+target.m.san+'.';
   return prefix+' puts '+m.san+' '+Math.abs(diff)+' points '+(diff>0?'ahead of ':'behind ')+target.m.san+'.';
 }).join(' ');
 draw(m,index);
}
function play(m){
 historyFens.push({turn:game.turn(),number:game.moveNumber(),san:m.san});
 game.move(m.san);
 $('examples').value='custom';selected=null;render();
}
function show(cells,side,moves){
 const last=historyFens.at(-1);
 $('last').textContent=last?'Last move  '+last.number+(last.turn==='w'?'. ':'... ')+last.san:'Select a move to explore the reply.';
 const reason=game.isGameOver()?'Game over. Choose another position or undo the last move.':
  game.isCheck()?'The side to move is in check. The engine skips both policies and searches legal evasions.':
  !moves.some(m=>!m.captured&&!m.promotion)?'Only captures or promotions are available. The policies give them no bonus.':'';
 $('active').hidden=Boolean(reason);
 $('joint').replaceChildren();$('direct').replaceChildren();
 if(reason){$('eligible').textContent='Policy off';$('summary').textContent=reason;draw(null);return}
 const ranked=rankMoves(cells,side,moves);
 const [j,d]=ranked.map(list=>list[0]),n=ranked[0].length;
 $('eligible').textContent=n+' of '+moves.length+' legal';
 const common=ranked[0].slice(0,5).filter(item=>ranked[1].slice(0,5).includes(item)).length;
 const leaders=j===d?'Both policies rank <b>'+j.m.san+'</b> first.':
  'JEPA ranks <b>'+j.m.san+'</b> first. Direct ranks it #'+j.score[1].rank+' and favors <b>'+d.m.san+'</b>.';
 $('summary').innerHTML=leaders+(n>1?' They share '+common+' of their top '+Math.min(n,5)+' moves.':'');
 ranked.forEach((list,i)=>{
   const parent=$(i?'direct':'joint');
   for(const item of list.slice(0,5)){
     const {m,key,score}=item,s=score[i],diff=score[1].rank-score[0].rank;
     const btn=document.createElement('button');
     btn.className='option';btn.dataset.key=key;
     btn.setAttribute('aria-label','Play '+m.san+', '+(i?'direct':'JEPA')+' rank '+s.rank+', '+s.bonus+' points');
     const badge=i?'':diff>0?'↑'+diff:diff<0?'↓'+(-diff):'·';
     btn.innerHTML='<small>'+s.rank+'</small><span>'+m.san+'</span><i data-rise="'+(diff>0?'up':diff<0?'down':'')+'">'+badge+'</i><b>'+s.bonus+'</b>';
     btn.style.setProperty('--bar',100*s.bonus/9500+'%');
     btn.onmouseenter=btn.onfocus=()=>inspect(item,i,ranked);
     btn.onclick=()=>play(m);
     parent.append(btn);
   }
 });
 inspect(j,0,ranked);
}
"""


def template():
    header = shared("<!doctype", '  <p class="hint">Select a piece')
    header = header.replace("JEPA-first NNUE", "JEPA policy").replace("JEPA-first ·", "JEPA policy ·")
    header = header.replace("</style>", STYLE + "</style>")
    header = header.replace('<div id="board"', '<div class="board-wrap"><div id="board"')
    header = header.replace('aria-label="Chess position"></div>',
                            'aria-label="Chess position"></div><svg id="arrow" viewBox="0 0 8 8" aria-hidden="true"></svg></div>')
    header = header.replace('<option value="end">', '<option value="castle">Castling</option><option value="end">')
    return "".join([
        header, PANEL,
        shared("<script>", "const pilotNet="), "const pilotNet=decode('@MODEL@');\n",
        shared("const f=Math.fround", "function forecast("),
        "samples.castle='r3k2r/ppp2ppp/2n1bn2/3q4/3P4/2N1BN2/PPP2PPP/R2QK2R b KQkq - 0 9';\n",
        INFERENCE,
        shared("function render(){", " const captures="),
        shared(" const ply=(game.moveNumber()", "       historyFens.push(game.fen());"),
        "       play(choices.find(m=>!m.promotion||m.promotion===$('promote').value));return;\n",
        shared("     }else selected=", " for(const btn of $('horizons')"),
        " show(cells,side,moves);\n}\n",
        shared("function load(fen)", "$('horizons').onclick"),
        "$('undo').onclick=()=>{if(historyFens.length){historyFens.pop();game.undo();selected=null;render()}};\n",
        shared("$('flip').onclick", "</html>"), "</html>\n",
    ])


def build(model=MODEL, out=OUT):
    net = model.read_bytes()
    policy = Path(str(model) + ".policy").read_bytes()
    if len(net) != 4 * 201481 or len(policy) != 4 * 2 * 20640:
        raise ValueError("Expected NNUE plus two folded 512→32→128 policies")
    sha = json.loads(model.with_suffix(".json").read_bytes())["sha256"]
    if sha[model.name] != sha256(net).hexdigest() or sha[model.name + ".policy"] != sha256(policy).hexdigest():
        raise ValueError("Policy files do not match training metadata")
    modules = ROOT / "node_modules"
    assets = {
        "MODEL": b64encode(net).decode(),
        "POLICY": b64encode(policy).decode(),
        "HASH": sha[model.name],
        "PHASH": sha[model.name + ".policy"],
        "LOGO": b64encode((ROOT / "public/jepafish.png").read_bytes()).decode(),
        "CHESS": (modules / "chess.js/dist/cjs/chess.js").read_text(encoding="utf8").split("//# sourceMappingURL")[0],
        "PIECES": subprocess.check_output(["node", "--input-type=module", "-e", PIECES], cwd=ROOT, text=True),
        "LICENSES": escape("\n\n".join(name + "\n" + (modules/name/"LICENSE").read_text(encoding="utf8")
                                     for name in ("chess.js", "react-chessboard"))),
    }
    page = template()
    for key, value in assets.items():
        page = page.replace("@" + key + "@", value)
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(page, encoding="utf8")
    print(out, out.stat().st_size)


if __name__ == "__main__":
    build()
