"""Package the offline JEPA Boosted viewer. Run from the repo with Python and Node."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path
import subprocess

if __package__:
    from .first_explorer import HTML, PIECES, ROOT
else:
    from first_explorer import HTML, PIECES, ROOT

MODEL = ROOT / "models/JEPA-Boosted.nnue"
OUT = ROOT / "runs/boosted/JEPA-Boosted.html"


def shared(start, end):
    """Reuse the offline board, serialization helpers and styles without a second web app."""
    i = HTML.index(start)
    return HTML[i:HTML.index(end, i)]


STYLE = r"""
.lead{border-left:3px solid var(--gold);background:#322b22;padding:10px 12px;margin-top:12px}
.lead strong{color:var(--gold)}
.focus{background:#382f21;color:var(--gold)}
.focus th{box-shadow:inset 3px 0 var(--gold);padding-left:8px}
#parts .focus th{padding-left:9px}
#parts small,#values small{display:block;font-size:10px;font-weight:400;letter-spacing:.4px;text-transform:none}
.calc{padding-top:14px;margin-top:16px;border-top:1px solid var(--line)}
.calc .row{margin-top:5px}
.calc b{font-weight:600}
.calc .hint{margin-top:6px}
.calc .formula{font-size:13px;font-weight:500}
.score{color:var(--gold)}
.scores strong{font-size:clamp(21px,2.7vw,32px)}
.scores{grid-template-columns:1fr 1fr 1fr}
.group th{font-size:13px}
@media(max-width:510px){
 .group th,.calc .formula{font-size:11px}
 .scores strong{font-size:clamp(16px,5vw,22px)}
 .scores div{padding-left:5px}
 #parts small,#values small{font-size:9px}
}
"""

PANEL = r"""
  <div class="calc">
   <div class="row"><h2>Static evaluation</h2><small>Centipawns</small></div>
   <div class="row"><span>Benchmark NNUE <b>V</b></span><b id="neural"></b></div>
   <div class="row"><span>Piece-square rules <b>R</b></span><b id="rules"></b></div>
   <div class="row score"><span>JEPA adjustment <b>A</b></span><b id="adjust"></b></div>
   <p class="hint formula" id="beforeFormula"></p>
   <p class="hint formula" id="afterFormula"></p>
   <p class="hint">Each average truncates toward zero. The rules keep half the weight, so only about half of the neural adjustment reaches the final score.</p>
  </div>
 </section>
 <section>
  <div class="row"><h2>What changes with JEPA?</h2><small id="horizon"></small></div>
  <div class="scores" aria-live="polite">
   <div><small>Before</small><strong id="before"></strong></div>
   <div><small>Boosted</small><strong id="after"></strong></div>
   <div><small>Change</small><strong id="delta"></strong></div>
  </div>
  <p class="hint">Both scores evaluate the displayed board before search. Positive centipawns favor White.</p>
  <div class="lead" id="explain"></div>
  <div class="row sep"><h2>Concepts by side</h2><small>6 plies ahead</small></div>
  <table aria-label="Exact current and predicted future concepts">
   <thead><tr class="group"><th></th><th colspan="2">Exact now</th><th class="gold" colspan="2">JEPA forecast</th></tr>
    <tr><th>Concept</th><th>White</th><th>Black</th><th class="gold">White</th><th class="gold">Black</th></tr>
   </thead><tbody id="values"></tbody>
  </table>
  <p class="hint" id="forecastNote"></p>
  <div class="row sep"><h2>Changes in White’s lead</h2><small>White − Black</small></div>
  <table aria-label="White minus Black differences and signed contributions">
   <thead><tr><th>Concept</th><th>Now</th><th>+6 plies</th><th>Change</th><th class="gold">Impact (cp)</th></tr></thead>
   <tbody id="parts"></tbody>
   <tfoot>
    <tr><th colspan="4">Raw neural adjustment</th><td id="raw"></td></tr>
    <tr class="total"><th colspan="4">Applied after ±100 cp cap and rounding</th><td id="capped"></td></tr>
   </tfoot>
  </table>
  <p class="hint">Each impact uses the learned weight for that concept and its unrounded change on the training scale. The largest absolute impact is highlighted.</p>
 </section>
</main>
<footer>
 <details><summary>How the engine measures the present</summary>
  <p><b>Material</b> counts pawns at 1, knights and bishops at 3, rooks at 5 and queens at 9. Training divides the total by 40.</p>
  <p><b>Space</b> counts distinct squares attacked on the opponent’s half, including defended friendly pieces. Training divides by 32.</p>
  <p><b>Activity</b> sums the squares attacked by each knight, bishop, rook and queen, excluding friendly targets. A square attacked by two pieces counts twice. The total is capped at 48 and divided by 48. These geometric attacks count pinned pieces.</p>
  <p><b>King safety</b> starts at 65 points. Add 11 for each friendly pawn adjacent to the king and subtract 16 for each square the opponent attacks in that ring or on the king’s own square. The score is bounded between 0 and 100, then divided by 100.</p>
 </details>
 <details><summary>How the forecast changes the score</summary>
  <p>The Benchmark NNUE encoder builds a 512-number representation from the pieces and side to move. Its value output supplies V in centipawns. A 16-unit predictor estimates the representation six half-moves later. The same eight concept outputs read that future representation. The forecast can fall outside the physical range.</p>
  <p>For each concept, subtract its exact current value from its forecast for each side on the training scale. Multiply those changes by the two learned weights, add them and convert to centipawns from White’s perspective. Sum all four contributions, cap at ±100 cp and round to obtain A.</p>
  <p id="weights"></p>
  <p>The weights were fitted to errors in V. A negative weight means the forecast gap tends to correct an overestimate, so its sign need not match the chess value of that feature in isolation.</p>
  <p>R comes from fixed material values and piece placement bonuses. At fewer than 14 pieces, the king bonus switches to favor centralization. The static score averages R and V + A. There is no search or simulated continuation in this viewer.</p>
  <pre>Benchmark NNUE SHA-256 @HASH@
JEPA Boosted weights SHA-256 @BOOSTHASH@</pre>
 </details>
 <details><summary>Third-party notices</summary><pre>@LICENSES@</pre></details>
</footer>
"""

INFERENCE = r"""
const units=['pawns','points','points','points'],scale=[40,100,100,100];
const square=i=>'abcdefgh'[i%8]+(8-(i>>3));
// White, Black pairs follow training/prepare.py. FEN cells start at a8.
function exact(board,cells){
 const result=new Float32Array(8);
 for(const [side,color] of ['w','b'].entries()){
   const king=cells.findIndex(p=>p?.color===color&&p.type==='k');
   let material=0,space=0,activity=0,shield=0,danger=0;
   for(let i=0;i<64;i++){
     const p=cells[i],own=p?.color===color;
     if(own)material+=({p:1,n:3,b:3,r:5,q:9,k:0})[p.type];
     const attackers=board.attackers(square(i),color);
     if(attackers.length&&(i<32)!==Boolean(side))space++;
     if(!own)for(const from of attackers)if('nbrq'.includes(board.get(from).type))activity++;
     if(Math.abs(i%8-king%8)<=1&&Math.abs((i>>3)-(king>>3))<=1){
       if(own&&p.type==='p')shield++;
       if(board.isAttacked(square(i),side?'w':'b'))danger++;
     }
   }
   result[side]=material/40;
   result[2+side]=space/32;
   result[4+side]=Math.min(activity/48,1);
   result[6+side]=clip(.65+.11*shield-.16*danger);
 }
 return result;
}
// Match the native folded evaluation in FP32 even at half-centipawn ties.
const gap=boost.subarray(25154,25162),skip=new Float32Array(512);
for(let i=0;i<8;i++)for(let j=0;j<512;j++)skip[j]+=gap[i]*pilotNet[196864+(i+1)*512+j];
$('weights').textContent='Impact in cp per unit of White’s changing lead, before rounding and the cap. '+
  names.map((n,i)=>n+' '+signed(gap[2*i]*100/scale[i],4)+' cp per '+(i?'point':'pawn')).join(' · ');
// For attribution, decode the full forecast and retain all eight unbounded outputs.
function boosted(board){
 const cells=board.board().flat(),side=Number(board.turn()==='b'),sign=side?-1:1;
 const z=embed(cells,side),hidden=new Float32Array(16);
 for(let j=0;j<16;j++)hidden[j]=Math.max(0,f(dot(boost,512*j,z)+boost[8192+j]));
 const future=z.map((x,i)=>f(f(x+dot(boost,8225+16*i,hidden))+boost[16417+i]));
 const now=exact(board,cells),later=new Float32Array(8),terms=[];
 for(let i=0;i<8;i++){
   const row=1+(i^side);
   later[i]=f(dot(pilotNet,196864+row*512,future)+pilotNet[201472+row]);
 }
 for(let i=0;i<8;i+=2){
   const mover=i+side,other=mover^1;
   const a=gap[i]*(later[mover]-now[mover]);
   const b=gap[i+1]*(later[other]-now[other]);
   terms.push(sign*100*(a+b));
 }
 const current=now.map((_,i)=>now[i^side]);
 const folded=f(dot(boost,8208,hidden)+boost[8224]);
 const raw=sign*f(100*f(folded+f(dot(skip,0,z)-dot(gap,0,current))));
 const adjust=round(Math.max(-100,Math.min(100,raw)));
 const value=f(dot(pilotNet,196864,z)+pilotNet[201472]);
 const neural=sign*round(Math.max(-20000,Math.min(20000,f(100*value))));
 const rules=pieceSquare(cells),before=Math.trunc((neural+rules)/2);
 return {now,later,terms,raw,adjust,neural,rules,before,after:Math.trunc((neural+rules+adjust)/2)};
}
function display(ply){
 const {now,later,terms,raw,adjust,neural,rules,before,after}=boosted(game);
 const strongest=terms.map(Math.abs).indexOf(Math.max(...terms.map(Math.abs)));
 const op=n=>(n<0?' − ':' + ')+Math.abs(n);
 const concept=i=>'<th>'+names[i]+'<small>'+units[i]+'</small></th>';
 const scores={before,after,delta:after-before,neural,rules,adjust,capped:adjust};
 for(const [id,value] of Object.entries(scores))$(id).textContent=signed(value);
 $('horizon').textContent='Ply '+ply+' → '+(ply+6);
 $('beforeFormula').textContent='Before · ('+signed(neural)+op(rules)+') ÷ 2 → '+signed(before)+' cp';
 $('afterFormula').textContent='Boosted · ('+signed(neural)+op(adjust)+op(rules)+') ÷ 2 → '+signed(after)+' cp';
 $('forecastNote').textContent=game.isGameOver()?'Game over. These are model outputs only. No continuation is possible.':
   'Material is in pawns. The other concepts use a 0–100 scale. Forecasts can exceed these ranges. Only the bar lengths are bounded.';
 $('explain').innerHTML='<strong>'+names[strongest]+'</strong> has the largest impact at <strong>'+signed(terms[strongest],2)+' cp</strong> before the cap and blend.';
 $('raw').textContent=signed(raw,3);
 $('values').innerHTML=names.map((_,i)=>{
   const k=i*2,vs=[now[k],now[k+1],later[k],later[k+1]];
   return '<tr>'+concept(i)+vs.map((x,j)=>'<td class="'+(j>1?'gold':'')+'">'+(x*scale[i]).toFixed(j>1||i===1||i===2?2:0)
       +'<span><i style="width:'+100*clip(x)+'%"></i></span></td>').join('')+'</tr>';
 }).join('');
 $('parts').innerHTML=names.map((_,i)=>{
   const k=i*2,a=(now[k]-now[k+1])*scale[i],b=(later[k]-later[k+1])*scale[i];
   return '<tr class="'+(i===strongest?'focus':'')+'">'+concept(i)+'<td>'+signed(a,i===1||i===2?2:0)+'</td><td>'+signed(b,2)
      +'</td><td>'+signed(b-a,2)+'</td><td class="gold">'+signed(terms[i],2)+'</td></tr>';
 }).join('');
}
"""


def template():
    layout = shared("<!doctype", '  <details id="published">')
    layout = layout.replace("JEPA-first NNUE", "JEPA Boosted").replace("JEPA-first ·", "JEPA Boosted ·")
    layout = layout.replace("</style>", STYLE + "</style>")
    return "".join([
        layout, PANEL,
        shared("<script>", "const pilotNet="),
        "const pilotNet=decode('@MODEL@'), boost=decode('@BOOST@');\n",
        shared("const f=Math.fround", "function forecast("),
        shared("const signed=", "function terms("),
        "let game,selected,flip=false;\n",
        shared("const historyFens=", "function conceptRows("),
        INFERENCE,
        shared("function render(){", " const captures="),
        shared(" const ply=(game.moveNumber()", " for(const btn of $('horizons')"),
        " display(ply);\n}\n",
        shared("function load(fen)", "$('horizons').onclick"),
        shared("$('undo').onclick", "</html>"), "</html>\n",
    ])


def build(model=MODEL, out=OUT):
    net = model.read_bytes()
    boost = Path(str(model) + ".boost").read_bytes()
    if len(net) != 4 * 201481 or len(boost) != 4 * 25170:
        raise ValueError("Expected a 512-wide NNUE and a packed JEPA Boosted predictor")
    modules = ROOT / "node_modules"
    assets = {
        "MODEL": b64encode(net).decode(),
        "BOOST": b64encode(boost).decode(),
        "HASH": sha256(net).hexdigest(),
        "BOOSTHASH": sha256(boost).hexdigest(),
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
