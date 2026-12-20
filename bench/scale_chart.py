"""Rebuild the offline width study from completed OpenBench manifests."""
from base64 import b64encode
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/"runs"
OUT=RUN/"scale/Scale.html"
TESTS=[
    (512,512,[424,431],"small_pooled"),(712,712,[435],None),(912,912,[421,430],"free_pooled"),
    (712,512,[436],None),(912,512,[432],None),
    (712,712,[437],None),(712,512,[438],None),(912,512,[434],None)]


def entry(width,base,ids,pool,summary):
    item=dict(width=width,base=base,ids=ids,nodes=ids[0] in {434,437,438})
    pairs=[]
    record=[0,0,0]
    for test in ids:
        path=RUN/f"match-{test}.json"
        if not path.exists():
            return item
        try:
            trial=json.loads(path.read_bytes())
        except json.JSONDecodeError:
            return item
        cfg=trial["config"]
        if "results" not in trial or trial["results"]["games"]!=cfg["games"]:
            return item
        result=trial["results"]
        assert not result["error"] and result["id"]==test
        assert cfg["tc"]==("N=8000" if item["nodes"] else "MT=20")
        assert cfg["dev_model"]=={512:"small-jepa.nnue",712:"medium-free.nnue",912:"large-free.nnue"}[width]
        opponent={512:"small",712:"medium",912:"large"}[base]+"-baseline.nnue"
        assert cfg["base_model"]==opponent or any(s.endswith("/"+opponent) for s in cfg["base_option"])
        pairs+=trial["pairs"]
        record=[v+result[k] for v,k in zip(record,("wins","draws","losses"))]
    assert sum(record)==len(pairs)*2
    if pool:
        combined=summary[pool]
        assert ids==combined["ids"] and record==[combined[k] for k in ("wins","draws","losses")]
        elo=combined["elo_lower_point_upper"]
    else:
        elo=result["openbench_elo_lower_point_upper"]
    nps=[round(sum(p[s+"_nodes"] for p in pairs)*1000/sum(p[s+"_uci_ms"] for p in pairs))
         for s in ("dev","base")]
    return dict(**item,record=record,elo=elo,nps=nps,score=100*(record[0]+.5*record[1])/sum(record))


PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline';img-src data:">
<title>JEPAfish · Width study</title>
<style>
*{box-sizing:border-box}body{background:#141311;color:#fff6e8;font:15px/1.5 "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums;margin:0}
main{width:min(1060px,94vw);margin:30px auto}header,nav,.line{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{justify-content:space-between}img{width:56px;border-radius:50%}h1,h2,p{margin:0}h1{letter-spacing:-.8px;font-size:26px}h2{font-size:18px;margin-top:22px}
small{color:#f2c889;letter-spacing:1.4px;font-weight:650;font-size:11px;text-transform:uppercase}
nav{gap:4px}button{font:inherit;font-weight:600;background:#2c2721;color:#e0d6c8;border:1px solid #574b3b;border-radius:6px;padding:7px 15px;cursor:pointer}
button[aria-pressed=true]{background:#f2c889;color:#24190f}button:hover{border-color:#f2c889}
p,footer{color:#c7bcae;margin-top:10px;font-size:14px}strong{color:#f2c889}
section{background:#211e1a;border:1px solid #3f382e;border-radius:12px;margin-top:9px;padding:12px 18px}
.grid{display:grid;grid-template-columns:145px 1fr 170px 126px;gap:16px;align-items:center;padding:13px 0;border-top:1px solid #403830}
.grid:first-child{border:0;color:#c7bcae;font-size:12px;padding:5px 0 12px}
.grid span{display:block;font-size:12px;color:#c7bcae}.axis{display:flex;justify-content:space-between}
.plot{height:38px;position:relative;background:linear-gradient(90deg,#443b31 1px,transparent 1px) 0 0/25% 100%;border-right:1px solid #443b31}
.plot:before{content:"";position:absolute;height:100%;left:50%;border-left:1px dashed #e6d9c3}
.plot i{position:absolute;height:14px;top:12px;border-inline:2px solid var(--c)}
.plot i:before{content:"";position:absolute;inset:6px 0 5px;background:var(--c)}
.plot b{background:var(--c);position:absolute;width:14px;height:14px;border-radius:50%;top:12px;transform:translateX(-50%);outline:2px solid #211e1a}
.score{font-size:17px}.value{color:var(--c);font-weight:650;font-size:18px}.details{grid-column:2/-1;color:#c7bcae}summary{cursor:pointer}
footer{border-top:1px solid #45382d;margin-top:20px;padding-top:12px}
@media(max-width:760px){.grid{grid-template-columns:1fr 1fr 1fr;gap:6px;font-size:13px}.plot,.axis{grid-column:1/-1;grid-row:2}.axis{padding-top:6px}.grid span{font-size:11px}.details{grid-column:2/-1}section{padding:9px}main{margin-top:14px}h1{font-size:21px}.value,.score{font-size:15px}}
</style>
<main>
<header><div class="line"><img src="data:image/png;base64,@LOGO@" alt=""><div><small>JEPAfish · Research</small><h1>Does a wider evaluator help?</h1></div></div>
<nav><button id="timed">20 ms per move</button><button id="fixed">8,000 nodes</button></nav></header>
<p id="intro"></p>
<div id="groups" aria-live="polite"></div>
<footer>
<details open><summary>How to interpret the results</summary>
<p>Each dot shows the JEPA engine’s Elo difference against the named NNUE opponent. A positive value favors JEPA. The line gives the 95% interval from paired OpenBench results with reversed colors. Intervals spanning zero leave the winner unresolved. These are exploratory comparisons without a correction for multiple tests.</p>
<p>All evaluators trained on 48,000 games. Total width counts both perspectives. The 512-wide model trains all 256 channels per side jointly on prediction, concepts and value. The 712 and 912 models add 100 and 200 channels per side respectively. Only the JEPA training objective updates those extra encoder channels. The value and concept outputs can still use them. Search uses the resulting static evaluator without running the training predictor.</p>
<p>The same-width comparisons test a training change. Facing a common 512-wide baseline also includes the cost of width. Each row’s score counts a draw as half a win. Comparing rows alone does not isolate a width effect.</p></details>
<p>Throughput is total reported nodes divided by the engine’s own elapsed time. It measures speed separately from playing strength. Pending rows have no completed result in this offline snapshot.</p>
</footer></main>
<script>
const data=@ROWS@,$=id=>document.getElementById(id),fmt=n=>(n>0?'+':'')+n.toFixed(1);
const limit=Math.max(100,Math.ceil(Math.max(...data.flatMap(d=>(d.elo||[]).map(Math.abs)))/20)*20);
const x=n=>50+n*50/limit;
function row(d){
 let s='<div class="grid" style="--c:'+(d.width===d.base?'#f2c889':'#89d0c8')+'"><div><b>'+d.width+' vs '+d.base+'</b><span>Tests '+d.ids.join(' + ')+'</span></div>';
 if(!d.elo)return s+'<div class="details">Pending</div></div>';
 let [lo,point,hi]=d.elo;
 return s+'<div class="plot"><i style="left:'+x(lo)+'%;width:'+(x(hi)-x(lo))+'%"></i><b style="left:'+x(point)+'%"></b></div>'+
 '<div class="value">'+fmt(point)+' Elo<span>'+fmt(lo)+' to '+fmt(hi)+'</span></div><div class="score">'+d.score.toFixed(2)+'%<span>'+d.record.join(' / ')+'</span></div></div>';
}
function render(nodes){
 $('timed').setAttribute('aria-pressed',!nodes);$('fixed').setAttribute('aria-pressed',nodes);
 const cur=data.filter(d=>d.nodes===nodes);
 const games=cur.flatMap(d=>d.record||[]).reduce((a,b)=>a+b,0);
 $('intro').innerHTML='<strong>'+games.toLocaleString('en-US')+' completed games</strong> · '+(nodes?'Equal node budgets allow slower engines more time.':'Equal time budgets let faster engines search more positions.');
 let html='';
 for(let matched of [true,false]){
  const rows=cur.filter(d=>(d.width===d.base)===matched);
  html+='<h2>'+(matched?'Against an NNUE of the same width':'Against the standard 512-wide NNUE')+'</h2><section><div class="grid"><div>JEPA vs NNUE</div><div class="axis"><div>−'+limit+'</div><div>0</div><div>+'+limit+'</div></div><div>Elo Δ · 95% interval</div><div>Score · W / D / L</div></div>'+rows.map(row).join('')+'</section>';
 }
 html+='<h2>Search speed</h2><section><div class="grid"><div>JEPA vs NNUE</div><div class="axis">Relative throughput</div><div>JEPA nodes/s</div><div>NNUE nodes/s</div></div>';
 for(const d of cur.filter(d=>d.nps)){
  const [a,b]=d.nps;html+='<div class="grid"><b>'+d.width+' vs '+d.base+'</b><div class="axis"><strong>'+fmt((a/b-1)*100)+'% vs opponent</strong></div><div>'+a.toLocaleString('en-US')+'</div><div>'+b.toLocaleString('en-US')+'</div></div>';
 }
 $('groups').innerHTML=html+'</section>';
}
$('timed').onclick=()=>render(false);$('fixed').onclick=()=>render(true);render(false);
</script></html>"""


def build():
    summary=json.loads((RUN/"scale/summary.json").read_bytes())
    rows=[entry(*test,summary) for test in TESTS]
    logo=b64encode((ROOT/"public/jepafish.png").read_bytes()).decode()
    OUT.write_text(PAGE.replace("@ROWS@",json.dumps(rows,allow_nan=False)).replace("@LOGO@",logo),encoding="utf8")
    print(OUT,[(r["ids"],r.get("elo")) for r in rows])


if __name__=="__main__":
    build()
