"""Rebuild the offline Championship.html from a local championship.json snapshot."""

import argparse
from html import escape
from base64 import b64encode
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render(data):
    title = escape(data.get("title") or "Engine championship")
    if not all(isinstance(data.get(k), list) for k in ("rows", "matches", "notes")):
        raise ValueError("A snapshot requires rows, matches and notes arrays")
    # Escaping '<' also protects an embedded string containing a closing script tag.
    payload = json.dumps(
        data, allow_nan=False, ensure_ascii=True, separators=(",", ":")
    )
    logo = b64encode((ROOT / "public/jepafish.png").read_bytes()).decode("ascii")
    review = (ROOT / "bench/v1-review.html").read_text(encoding="utf-8")
    paper = ""
    if data.get("final") and data.get("trainingGames") == 1_000_000:
        from research_report import review_html
        review = review_html(review, data)
        paper = (
            '<a class="paper" href="./JEPAfish.pdf" target="_blank" rel="noreferrer">Paper (PDF)</a>'
        )
    elif "{{scorecards}}" in review:
        review = ""
    styles = (ROOT / "bench/research_report.css").read_text(encoding="utf8")
    return (
        PAGE.replace("@@TITLE@@", title)
        .replace("</style>", styles + "\n</style>", 1)
        .replace("@@LOGO@@", "data:image/png;base64," + logo)
        .replace("@@PAPER@@", paper)
        .replace("@@REVIEW@@", review if data.get("final") else "")
        .replace("@@DATA@@", payload.replace("<", r"\u003c"))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "snapshot", type=Path, nargs="?", default=ROOT / "championship.json"
    )
    args = parser.parse_args()
    data = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
    out = ROOT / "Championship.html"
    out.write_text(render(data), encoding="utf-8", newline="\n")
    games = [m for k in ("matches", "benchmarkMatches", "rivalMatches") for m in data.get(k, [])]
    print(f"{out.name} · {len(data['rows'])} engines · {len(games)} matches · "
          f"{sum(m['games'] for m in games):,} games")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>@@TITLE@@</title>
<link rel="icon" href="https://justin-diamond.github.io/JEPAfish/jepafish.png">
<style>
:root{--bg:#141311;--panel:#201e1b;--soft:#2c2823;--rule:#423a32;--text:#faf6ee;--dim:#c1b7a8;--mint:#e8c08a;--lavender:#c5b6cf;--rose:#f5a49a;--gold:#e9c78d;--blue:#88cbfa}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 Inter,"Segoe UI",system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:94%;max-width:1550px;margin:auto}
button,input{color:inherit;font:inherit}
button,a{transition:background .15s,color .15s}
button{border:0;cursor:pointer;background:transparent;padding:0}
button:hover,a:hover{color:var(--mint)}
a{color:var(--mint);text-underline-offset:3px}
:focus-visible{outline:2px solid var(--mint);outline-offset:-2px}
button,nav,header,.brand,.tools,.tabs,.filterbar,.filters,label,.inline,.identity,.cta,.record,footer,.explainer,.dialog-head{display:flex;align-items:center}
button,header,.brand,.tools,.tabs,.filterbar,.filters,label,.inline,.identity,.cta,.record,footer,.explainer,.dialog-head{gap:9px}
button{justify-content:center}
svg{height:18px;width:18px;flex-shrink:0;vertical-align:middle}
.symbols{position:absolute;width:0;height:0;overflow:hidden}
h1,h2,p,dl,dd{margin:0}
header{min-height:69px;border-bottom:1px solid var(--rule);gap:22px}
.brand{font-size:20px;font-weight:700;letter-spacing:-.6px;white-space:nowrap}
.brand svg{color:var(--mint);width:34px;height:34px}
.title{border-left:1px solid #44494a;padding-left:22px;font-size:15px;font-weight:500;color:#c0c8cc}
.tools{margin-left:auto;flex-shrink:0}
.tools button,.close,.empty button{padding:8px 12px;border-radius:7px;font-size:13px;font-weight:550}
.tools button:last-child,.close,.empty button{border:1px solid #414649;background:var(--soft)}
.tools button:hover,.close:hover,.empty button:hover{background:#40392e}
.hero{display:grid;grid-template-columns:minmax(266px,1.4fr) minmax(190px,1fr) repeat(3,minmax(120px,.74fr));align-items:center;gap:24px;padding:31px 4px 27px}
.hero h1{font-size:clamp(24px,2vw,33px);letter-spacing:-1.1px;line-height:1.2;margin:6px 0 8px}
.kicker{font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:var(--mint)}
.kicker svg{width:14px;height:14px}
.hero p,.hint,footer,.explainer,dt,.secondary,.method li{color:var(--dim)}
.hero p,.hint,footer,.explainer,.secondary{font-size:12px}
.stat{padding-left:clamp(14px,2.5vw,38px);border-left:1px solid var(--rule)}
.stat>span,.result>span{display:block;color:#cad1d2;font-size:12px;font-weight:550}
.stat strong,.result strong{font-size:26px;font-weight:650;letter-spacing:-.8px;display:block;margin:3px 0}
.stat small{font-size:16px;color:var(--dim)}
.result strong{color:var(--mint)}
.record{margin-top:7px;font-size:12px;justify-content:space-between;gap:5px}
.w{color:var(--mint)}.d{color:#c5cdd0}.l{color:var(--rose)}
.meter,.interval{display:flex;overflow:hidden;border-radius:2px;background:#373d40;position:relative}
.meter{height:5px}
.meter i{background:var(--mint)}
.meter i:nth-child(2){background:#9ca7ac}
.meter i:last-child{background:var(--rose)}
.panel{border:1px solid var(--rule);border-radius:12px;background:var(--panel);overflow:hidden}
.tabs{justify-content:space-between;padding:0 21px;border-bottom:1px solid var(--rule)}
nav{gap:28px;overflow:auto;scrollbar-width:thin}
nav button{height:53px;flex-shrink:0;color:#c1c8cb;font-weight:550;gap:8px}
nav button[aria-pressed=true]{color:var(--mint);box-shadow:inset 0 -3px var(--mint)}
#count{color:var(--dim);font-size:12px;white-space:nowrap}
.filterbar{justify-content:space-between;padding:15px 20px;flex-wrap:wrap}
label{height:35px;padding:0 10px;color:var(--dim);background:#171510;border:1px solid #504a40;border-radius:7px;min-width:245px}
label:focus-within{border-color:var(--mint)}
input{background:none;color:var(--text);border:0;outline:none!important;width:100%;font-size:13px}
input::placeholder{color:#9da6aa}
.filters{gap:4px;flex-wrap:wrap}
.filters button{padding:7px 12px;border-radius:6px;color:var(--dim);font-size:13px;font-weight:500}
.filters button:hover{background:#272d2f}
.filters button[aria-pressed=true]{background:#4a4033;color:white}
.dot{width:7px;height:7px;background:#b8c2c5;display:inline-block;border-radius:50%;flex-shrink:0}
.dot.Candidate{background:var(--mint)}.dot.External{background:var(--blue)}.dot.Benchmark{background:var(--gold)}.dot.Internal{background:var(--lavender)}
.explainer{padding:0 21px 14px;justify-content:space-between;flex-wrap:wrap;gap:5px}
#perspective{color:#d1d8d9}
#scroll{overflow:auto;max-height:76vh;min-height:138px;scrollbar-color:#586164 #22272a;scrollbar-width:thin;isolation:isolate;border-top:1px solid var(--rule)}
table{width:100%;border-collapse:separate;border-spacing:0;font-size:13px;white-space:nowrap}
td,th{padding:10px 14px;text-align:right;vertical-align:middle}
thead th{padding:0;position:sticky;top:0;z-index:3;background:#332e27;box-shadow:inset 0 -1px 0 #393f42}
th button{width:100%;justify-content:flex-end;font-size:12px;color:#c3cccf;gap:5px;white-space:nowrap;font-weight:600;text-align:right;min-height:40px;padding:8px 14px}
th button:hover{background:#38332c}
th button svg{height:13px;width:13px;color:#828c90}
th[aria-sort] button,th[aria-sort] svg{color:var(--mint)}
th[aria-sort=descending] svg{transform:rotate(180deg)}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--row);z-index:2}
th:first-child{z-index:4;background:#332e27}
th:first-child button{padding-left:22px;justify-content:flex-start}
td:first-child{padding:0 7px 0 12px}
td:last-child,th:last-child button{padding-right:22px}
tbody tr{--row:var(--panel)}
td{background:var(--row);border-bottom:1px solid #38332c;height:55px}
tbody tr:last-child td{border-bottom:none}
tr.candidate{--row:#403121;color:#fff0d2}
tr.candidate>td:first-child{box-shadow:inset 3px 0 var(--mint)}
tr.candidate .identity{color:var(--mint)}
tr.main-row:hover,tr.main-row.expanded{--row:#302b25}
tr.candidate:hover,tr.candidate.expanded{--row:#493927}
.identity{width:100%;justify-content:flex-start;text-align:left;font-weight:600;min-width:198px;max-width:290px;white-space:normal;padding:9px 3px}
.identity .name{line-height:1.35}
.identity svg{width:14px;height:14px;color:#96a1a5}
.identity[aria-expanded=true] svg{transform:rotate(90deg);color:var(--mint)}
.identity span small{display:block;font-weight:450;font-size:11px;color:var(--dim);margin-top:1px}
.identity .dot{margin-right:1px}
.elo,.percent{font-weight:650}
.percent{display:block;min-width:60px}
td .secondary{font-size:11px;display:block;margin-top:2px}
td .meter{margin-top:6px;min-width:95px;height:4px}
td .record{margin:0;font-size:12px}
td .record span{min-width:24px}
.interval{position:relative;width:124px;margin:6px 0 0 auto;height:9px;background:transparent}
.interval:before,.interval:after{content:"";position:absolute;background:#51595c}
.interval:before{top:4px;left:0;width:100%;height:1px}
.interval:after{left:50%;height:100%;width:1px;background:#7d8b91}
.interval i,.interval b{position:absolute;z-index:1;background:currentColor}
.interval i{height:3px;top:3px;border-radius:3px}
.interval b{width:7px;height:7px;top:1px;border-radius:50%;transform:translateX(-50%)}
td a{text-decoration:none;color:#c1e4fb;font-size:12px}
td a svg{width:14px;height:14px;margin-left:4px}
tr.detail td{padding:0;background:#191713;position:static}
.detail article{padding:18px 28px 21px;white-space:normal;position:sticky;left:0;width:var(--scroll-width);max-width:94vw}
.detail h2{font-size:15px;font-weight:600;letter-spacing:-.2px}
.detail .inline{flex-wrap:wrap;justify-content:space-between}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:14px;margin-top:16px}
dt{font-size:12px}
dd{font-weight:600;margin-top:3px;overflow-wrap:anywhere}
.detail p{font-size:13px;color:#bec8cc;margin-top:13px;max-width:95ch;overflow-wrap:anywhere}
.cta{flex-wrap:wrap}
.empty{display:grid;place-items:center;gap:15px;padding:35px 14px;color:var(--dim);text-align:center}
.empty[hidden]{display:none}
footer{padding:15px 1px 25px;justify-content:space-between;flex-wrap:wrap}
footer button{color:#c9d3d5;font-size:12px;text-decoration:underline;text-underline-offset:3px}
dialog{background:var(--panel);color:var(--text);width:min(91vw,720px);padding:24px;border:1px solid #424a4c;border-radius:12px;max-height:86vh;line-height:1.6}
dialog::backdrop{background:#050607bf}
.dialog-head{justify-content:space-between;margin-bottom:14px}
dialog h2{font-size:20px}
dialog h3{font-size:14px;color:var(--mint);margin:18px 0 6px}
dialog p{color:#c5ced1}
dialog ul{padding-left:18px;overflow-wrap:anywhere}
dialog li{margin:8px 0}
.close{padding:6px}
@media(max-width:1140px){
.hero{gap:16px;grid-template-columns:minmax(215px,1.4fr) minmax(155px,1fr) repeat(3,minmax(100px,.8fr))}
.stat{padding-left:16px}
.stat strong,.result strong{font-size:23px}
td,th button{padding-left:10px;padding-right:10px}
}
@media(max-width:910px){
.hero{grid-template-columns:repeat(3,1fr);gap:18px;padding:22px 0}
.intro{grid-column:span 2}
.hero .stat:nth-child(3){border:0;padding-left:0}
#count{display:none}
.tabs{padding:0 15px}
nav{gap:22px}
.filterbar{gap:10px;padding:13px 15px}
label{flex:1}
.explainer{padding:0 15px 11px}
}
@media(max-width:670px){
main{width:96%}
header{gap:10px;flex-wrap:wrap;padding:12px 5px}
.title{order:3;width:100%;font-size:13px;border:0;padding:0}
.brand{font-size:17px}
.brand svg{width:27px;height:27px}
.tools{gap:2px}
.tools button{padding:7px;font-size:12px}
.tools svg{width:15px}
.hero{padding:18px 6px;gap:16px 8px;grid-template-columns:1fr 1fr 1fr}
.intro{grid-column:span 3}
.hero h1{font-size:24px;margin:3px 0 5px}
.hero .result{grid-column:span 3;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.result .breakdown{flex:1;min-width:113px}
.result .record{margin-top:4px}
.stat{padding-left:10px}
.stat strong,.result strong{font-size:19px}
.stat p,.hero .stat span{font-size:11px}
.stat small{font-size:12px}
.tabs{padding:0 10px}
nav{gap:18px}
nav button{font-size:13px;height:46px}
nav svg{display:none}
.filterbar{padding:12px 9px}
.filters{gap:2px}
.filters button{font-size:12px;padding:6px 7px;gap:5px}
.filters button .dot{height:6px;width:6px}
label{width:100%}
.identity{min-width:142px;max-width:156px;font-size:12px;gap:6px}
.identity .dot{display:none}
td:first-child{padding-left:5px}
th:first-child button{padding-left:12px}
.explainer{padding:0 10px 11px;font-size:11px}
.detail article{padding:15px}
#scroll{max-height:72vh}
}

.forecast-strip{display:flex;align-items:center;gap:20px;font-size:12px;padding:10px 16px;margin:-5px 0 19px;border:1px solid var(--rule);border-radius:8px;background:#191713;color:var(--dim)}
.forecast-strip strong{font-weight:550;color:#e5e9e9}
.forecast-strip span{display:flex;align-items:center;gap:6px;white-space:nowrap}
.forecast-strip b{font-weight:600;color:#e5e9e9}
.forecast-strip .h4{background:#91d3ca}
.forecast-strip .h6{background:var(--mint)}
.forecast-strip .h8{background:var(--lavender)}
.spectrum{flex:1;display:flex;height:6px;overflow:hidden;border-radius:3px;gap:2px}
button:disabled{opacity:.45;cursor:default}
@media(max-width:910px){.forecast-strip{gap:10px;flex-wrap:wrap}.forecast-strip span:last-child{display:none}.spectrum{min-width:65px}}
@media(max-width:670px){.forecast-strip{padding:10px 8px;margin-top:2px;justify-content:space-between;font-size:11px;gap:8px}.spectrum{min-width:38%}.forecast-strip strong{width:45%}.forecast-strip span{gap:4px}}
.tools a,.story a,.resources a{text-decoration:none;font-weight:600}
.tools a{background:var(--mint);color:#20170c;padding:9px 14px;border-radius:7px;white-space:nowrap}
.tools a:hover{background:#ffda9d}
.tools .paper{background:#372b1e;color:#ffda9d;box-shadow:inset 0 0 0 1px #906f44}
.tools .paper:hover{background:#4b3924}
@media(max-width:940px){header .title{display:none}}
@media(max-width:570px){
  header .tools{width:100%;justify-content:space-between}
  header .tools a{padding-inline:7px}
}
.story{display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding:0 2px 18px;margin-top:0}
.story .game{display:flex;flex:1;gap:15px;align-items:center;color:var(--text)}
.story .game b{color:var(--gold);font-size:19px;white-space:nowrap;letter-spacing:-.6px}
.story .game small{display:block;color:var(--dim);font-weight:400;margin-top:2px}
.story .game:hover span{color:var(--gold)}
.story>a:not(.game){font-size:13px}
.story .review-link{padding:8px 12px;border:1px solid #916e45;border-radius:6px}
#views{min-width:0;gap:clamp(14px,1.8vw,27px)}
#views button{height:48px;font-size:13px}
#results .filterbar{padding-block:11px}
#results .explainer{padding-bottom:10px}
#results #perspective{font-weight:600;color:var(--text)}
#results .identity{min-width:162px;max-width:240px;min-height:36px;gap:6px;padding:5px 3px}
#results .rank{min-width:19px;text-align:right;font-weight:500;color:var(--dim)}
#results .main-row td{height:41px;padding-block:3px}
#results .main-row td:not(:first-child),#results th:not(:first-child) button{padding-inline:clamp(6px,.7vw,11px)}
#results :is(td,th).rival-stat{color:#b9d6cf}
#results th.rival-stat:not([aria-sort]) button{color:inherit}
#results td .secondary{line-height:1.12;margin:0}
#results td .meter{margin-top:3px;height:3px}
#results td .interval{height:9px;width:85px;margin-top:1px}
#results td a{display:inline-flex;align-items:center;min-height:30px}
#results td a:hover{text-decoration:underline}
#results td.opponent{text-align:left;max-width:180px;white-space:normal}
#results th.opponent button{justify-content:flex-start}
#results .bound{color:var(--dim);font-size:12px;cursor:help}
#total td{border-bottom:1px solid #826038}
#total td:first-child{font-weight:650;padding-left:22px;color:var(--gold)}
#results .totals-label{display:block;font-weight:400;font-size:11px;color:var(--dim)}
#results .main-row .summary{white-space:normal;line-height:1.3}
#results .section-title{color:var(--text);font-size:15px;font-weight:610;letter-spacing:-.25px}
#results .section-title small{display:block;font-weight:400;font-size:12px;color:var(--dim);letter-spacing:0}
#results [hidden]{display:none}
@media(max-width:1110px){#views svg{display:none}}
@media(max-width:910px){
  #views{width:100%;display:flex;flex-wrap:wrap;gap:0 20px}
  #views button{height:39px}
  #results .filterbar{align-items:center}
}
@media(max-width:670px){
  #hero{gap:12px 8px;padding-block:12px}
  #hero .intro{display:flex;flex-wrap:wrap;align-items:center;gap:2px 10px}
  #hero .kicker{width:100%;font-size:10px}
  #hero h1{font-size:21px}
  #hero .intro p{font-size:11px}
  #hero+.forecast-strip{margin-bottom:12px}
  #summary.section-title{display:none}
  #results .filterbar{padding-block:8px}
  #views{display:grid;grid-template-columns:repeat(3,1fr);gap:2px 8px;padding:4px 0}
  #views button{font-size:12px;line-height:1.2;height:38px}
  #results .identity{min-width:115px;max-width:130px;gap:3px}
  #results .rank{min-width:15px;font-size:11px}
  #results .main-row td:not(:first-child),#results th:not(:first-child) button{padding-inline:7px}
  #results td.opponent{min-width:115px;max-width:125px;font-size:12px}
  #results td .record{gap:2px;font-size:11px}
  #results td .meter{min-width:83px}
  #results .percent{min-width:44px}
  #results .section-title{width:100%;font-size:14px}
  #total td:first-child{padding-left:12px}
}
@media(max-width:440px){
  header .tools #method{display:none}
  header .tools #download{padding-inline:5px}
  header .brand{font-size:16px}
  header .brand img#mark{width:30px}
}
.review{max-width:900px;margin:30px auto 48px;line-height:1.68;color:#d7dcde;font-size:15px}
.review h2,.review h3{color:var(--text);letter-spacing:-.4px;line-height:1.25;margin-top:2em;margin-bottom:.65em}
.review h2{font-size:25px}.review h3{font-size:19px}.review p{margin:12px 0}.review strong{color:#fff}
.review code{color:var(--mint);font-size:14px}
.review ul{padding-left:22px}.review li{margin:7px 0}
.review .numbers{white-space:normal;background:var(--panel);padding:16px 20px;border-left:3px solid var(--mint);border-radius:3px}
.review .resources{display:flex;gap:18px;flex-wrap:wrap;font-size:13px}
.review h3,.review h2{scroll-margin-top:16px}
.review .study-table{overflow:auto;border:1px solid var(--rule);border-radius:10px;margin:18px 0;isolation:isolate}
.study-table table{font-size:14px;color:var(--text)}
.study-table td,.study-table th{padding:10px 13px;height:auto;position:static}
.study-table th:first-child,.study-table td:first-child{position:sticky;left:0;padding:10px 14px}
.study-table thead th{font-size:12px;color:var(--dim);font-weight:600}
.study-table tbody th{font-weight:600;border-bottom:1px solid var(--rule)}
.study-table tbody tr:last-child th{border-bottom:0}
.study-table tr.fish{--row:#332b21;color:var(--mint)}.study-table tr.control{color:#91d3ca}
.study-table caption{text-align:left;padding:10px 14px;background:var(--panel);font-weight:600;white-space:normal}
.study-table tbody td:last-child{padding-right:16px}
.review .pair{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin:16px 0 8px}
.review .pair article{background:var(--panel);padding:16px 18px;border:1px solid var(--rule);border-radius:10px}
.review .pair h4{margin:0 0 12px;display:flex;align-items:center;gap:10px;color:var(--mint)}
.review .pair article+article h4{color:#91d3ca}
.review .pair img{height:34px;width:34px;border-radius:50%}
.review .pair b{font-size:23px;line-height:1.2}
.review .pair small{display:block;margin:6px 0;color:var(--dim);font-size:13px}
.review .pair .meter{margin:10px 0 4px;height:8px}
@media(max-width:600px){.review .pair{grid-template-columns:1fr}.study-table table{font-size:13px}.study-table th:first-child,.study-table td:first-child{padding:9px}}
@media(max-width:740px){.story{gap:10px 18px;padding:2px 7px 13px}.story .game{flex-basis:100%}.story .game b{font-size:16px}.story .game span{font-size:13px}.review{padding:0 10px}.tools a{font-size:12px;padding:8px}.brand img{width:36px}.title{display:none}.tools svg{display:none}.tools button{padding:7px}.brand{gap:5px}}
</style>
</head>
<body>
<svg class="symbols" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<defs>
<symbol id="knight" viewBox="0 0 36 36">
<path fill="currentColor" fill-rule="evenodd" d="M7 29h23v3H6zM9 27c.1-4.6 3.4-8 7.5-10.9L10 18.5 6 16 16 5l-.4-3.7L21 4c8 2 10.5 8.3 9.4 16.5L29 27zm8-18a1.35 1.35 0 1 0 0 2.7A1.35 1.35 0 1 0 17 9Z"/>
<path fill="none" stroke="#141311" stroke-width="1.6" d="M25 26c1.5-6 1-10-1.5-13.4"/>
</symbol>
</defs>
</svg>
<main>
<header><a class="brand" style="text-decoration:none;color:inherit" href="https://justin-diamond.github.io/JEPAfish/"><img id="mark" style="border-radius:50%" alt="" src="@@LOGO@@" width="39">JEPAfish Arena</a><div class="title">@@TITLE@@</div>
<div class="tools"><button id="method">Method</button><button id="download">Export CSV</button>@@PAPER@@<a href="https://justin-diamond.github.io/JEPAfish/?play=1">Play JEPAfish</a></div></header>
<section class="hero" id="hero" aria-label="JEPAfish results"></section>
<div class="story"><a class="game" href="https://justin-diamond.github.io/JEPAfish/?test=82&amp;game=81&amp;ply=62&amp;view=projection"><b>40. Qg5#</b><span>Replay the win over Stockfish 19 ↗<small>Earlier 7.98M run · Game 81 · Unrestricted Stockfish 19</small></span></a>
<a href="https://justin-diamond.github.io/JEPAfish/?watch=1">Watch a new match</a>
<a href="https://justin-diamond.github.io/JEPAfish/?games">Browse games</a>
<a href="#training-data">Training results ↓</a>
<a href="https://justin-diamond.github.io/JEPAfish/?leaderboard=1">Leaderboard</a>
<a href="#review" class="review-link">Read the engine report ↓</a></div>
<section class="panel" id="results" aria-label="Engine comparison">
<div class="tabs"><nav id="views" aria-label="Comparison view"></nav><span id="count" role="status"></span></div>
<div class="filterbar">
<div id="summary" class="section-title"></div>
<div class="filters" id="filters" role="group" aria-label="Engine group"></div>
<label id="searchbox"><input id="query" type="search" placeholder="Search engines" aria-label="Search engines"></label>
</div>
<div class="explainer"><span id="perspective"></span><span id="caption"></span></div>
<div id="scroll" tabindex="0" role="region" aria-label="Sortable comparison data">
<table aria-describedby="perspective caption"><thead id="head"></thead><tbody id="total"></tbody><tbody id="entries"></tbody></table>
<div id="empty" class="empty" hidden><p>No results for these filters.</p><button id="reset">Clear filters</button></div>
</div>
</section>
<footer><span>Select an engine for details. A dash means the value is unavailable.</span><button id="method2">How to read the results</button></footer>
@@REVIEW@@
<dialog id="help" aria-labelledby="help-title">
<div class="dialog-head"><h2 id="help-title">How to read the results</h2><button aria-label="Close" id="close" class="close"></button></div>
<h3>Reading the score</h3>
<p id="score-method"></p>
<p>A win earns one point, a draw half a point and a loss zero. Score divides those points by games played. Win % counts only outright wins. Select a game count to open the corresponding replays in JEPAfish Arena. The CSV contains the filtered rows of the active tab.</p>
<h3>Reading the estimates</h3>
<p id="rating-method"></p>
<p>Δ Elo uses only the two engines’ head-to-head games. A positive value favors the engine whose record appears in the row. Bars show OpenBench’s 95% intervals. Expand a row for the endpoints. A sweep has no finite estimate. Where available, ≥ or ≤ marks a one-sided 95% bound.</p>
<h3>Move quality and speed</h3>
<p>ACPL is average centipawn loss on judged moves. Lower is better. The three loss thresholds overlap. A 200-centipawn loss also counts toward both lower thresholds. Best move means the chosen move matched the judge’s first choice.</p>
<p>Average time includes communication with the engine, measured in milliseconds per move. Depth is the mean completed search depth in plies. One ply is one player’s move. Selective depth measures how far the engine looked in its deepest lines. Search engines count nodes differently, so comparisons of node rates need care.</p>
<section id="study-notes"></section>
</dialog>
<noscript>Enable JavaScript to read this standalone comparison.</noscript>
</main>
<script id="report" type="application/json">@@DATA@@</script>
<script>

"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("report").textContent);
const candidate=data.rows.find(r=>r.group==="Candidate");
const candidateName=candidate?.name||"JEPAfish";
const roundRobin=Array.isArray(data.rivalMatches);
const players=new Map(data.rows.map(r=>[r.name,r]));
const engineURL=name=>{
  const key=name===candidateName?"fish":name==="Benchmark NNUE"?"benchmark":name.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/-+$/,"");
  return "https://justin-diamond.github.io/JEPAfish/?games="+key;
};
const matchSets={matches:data.matches,benchmark:data.benchmarkMatches||[],rivals:data.rivalMatches||[]};
const allMatches=Object.values(matchSets).flat();
const gameCount=allMatches.reduce((n,r)=>n+r.games,0);
for(const r of [...allMatches,...data.rows])r.winPct=r.games?100*r.w/r.games:null;
for(const r of allMatches){
  r.dev??=candidateName;
  r.oppElo=players.get(r.name)?.elo;
}
for(const row of data.rows)row.url=roundRobin?engineURL(row.name):data.matches.find(m=>m.name===row.name)?.url;
const escapeText=x=>String(x??"").replace(/[&<>"']/g,s=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[s]));
const fmt=(n,dec=0)=>Number.isFinite(n)?n.toLocaleString("en-US",{minimumFractionDigits:dec,maximumFractionDigits:dec}):"—";
const signed=n=>Number.isFinite(n)?(n>0?"+":"")+fmt(n,1):"—";
const percent=n=>Number.isFinite(n)?fmt(n,1)+"%":"—";
const short=n=>Number.isFinite(n)?n.toLocaleString("en-US",{notation:"compact",maximumFractionDigits:2}):"—";
const sub=x=>'<span class="secondary">'+x+'</span>';
const paths={
  sort:"M7 9l5-5 5 5M7 15l5 5 5-5",arrow:"M12 20V4M5 11l7-7 7 7",
  expand:"m9 6 6 6-6 6",link:"M7 17 18 6M8 6h10v10",close:"M5 5l14 14M5 19 19 5",
  method:"M12 16v-5M12 8h.01M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Z",
  download:"M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",search:"M17.5 17.5 22 22M19 11a8 8 0 1 1-16 0 8 8 0 1 1 16 0Z",
  lock:"M6 10h12v11H6ZM8 10V7a4 4 0 0 1 8 0v3M12 14v3",
  standings:"M3 20V10h6v10M9 20V4h6v16M15 20v-7h6v7M2 20h20",
  quality:"M3 12h5l3-8 4 16 3-8h4",searches:"M12 4v6m-8 6v-6h16v6M2 16h4v4H2ZM10 16h4v4h-4ZM18 16h4v4h-4ZM12 10v6",
  matches:"M3 7h18l-5-5M21 17H3l5 5"
};
const icon=name=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[name]+'"/></svg>';
function link(url,title,description){
  if(!url||typeof url!=="string"||/[\x00-\x1f]/.test(url))return "";
  if(!/^https?:\/\//i.test(url)&&!/^\.?\.?\/?[a-z0-9_-][a-z0-9_. /-]*$/i.test(url))return "";
  const attrs=description?' title="'+escapeText(description)+'" aria-label="'+escapeText(description)+'"':"";
  return '<a href="'+escapeText(url)+'" target="_blank" rel="noopener noreferrer"'+attrs+'>'+escapeText(title)+icon("link")+'</a>';
}
function record(r,large=false){
  if(!r.games||![r.w,r.d,r.l].every(Number.isFinite))return large?"":"—";
  const values=[r.w,r.d,r.l];
  const bar='<div class="meter" aria-hidden="true">'+values.map(v=>'<i style="width:'+100*v/r.games+'%"></i>').join("")+'</div>';
  const numbers='<div class="record" aria-label="'+r.w+' wins, '+r.d+' draws, '+r.l+' losses">'+values.map((v,i)=>'<span class="'+"wdl"[i]+'">'+fmt(v)+(large?" "+"WDL"[i]:"")+'</span>').join("")+'</div>';
  return '<div class="breakdown">'+(large?bar+numbers:numbers+bar)+'</div>';
}
function range(lo,hi,dec=0){
  return lo==null&&hi==null?"":fmt(lo,dec)+" to "+fmt(hi,dec);
}
function hero(){
  const c=candidate||{}, rivals=data.matches.filter(m=>m.games&&(roundRobin||m.group==="External")).length;
  const stat=(label,v,desc)=>'<div class="stat"><span>'+label+'</span><strong>'+v+'</strong><p>'+desc+'</p></div>';
  $("hero").innerHTML='<div class="intro"><span class="inline kicker">'+icon("lock")+(data.final===false?'In progress':'Official results')+' · 20 ms per move</span><h1>'+escapeText(candidateName)+'</h1><p>'+
    (c.games?fmt(c.games)+' games · '+rivals+(roundRobin?' ':' external ')+(rivals===1?'opponent':'opponents'):'Awaiting games')+(c.rank?' · #'+fmt(c.rank)+' of '+fmt(data.rows.length):'')+'</p></div>'+
    '<div class="result"><span>'+(roundRobin?'Overall score':'External score')+'</span><strong>'+percent(c.scorePct)+'</strong>'+record(c,true)+'</div>'+
    stat("Estimated Elo",fmt(c.elo),"95% CI "+(range(c.eloLo,c.eloHi)||"—"))+
    stat("Mean loss",fmt(c.acpl,1)+(c.acpl==null?"":' <small>cp</small>'),c.n?fmt(c.n)+' judged moves':'ACPL')+
    stat("Deployment",fmt(c.mb,2)+(c.mb==null?"":' <small>MB</small>'),fmt(c.parameters)+' parameters');
  const h=data.horizons||{},total=Object.values(h).reduce((a,b)=>a+b,0);
  if(total>0){
    const strip=document.createElement("div");
    strip.className="forecast-strip";
    strip.innerHTML='<strong>Forecast distance</strong><div class="spectrum" aria-hidden="true">'+[4,6,8].map(k=>'<i class="h'+k+'" style="width:'+100*h[k]/total+'%"></i>').join("")+'</div>'+
      [4,6,8].map(k=>'<span title="'+fmt(h[k])+' moves"><i class="dot h'+k+'"></i>'+k+' plies <b>'+percent(100*h[k]/total)+'</b></span>').join("")+
      '<span>'+fmt(total)+' JEPAfish moves</span>';
    $("hero").after(strip);
  }
}
const fields={
 winPct:["Win %","Percentage of games won outright"],
 name:["Engine"],group:["Group"],dev:["Engine","Scores and records are for this engine"],rank:["Rank","Rank by estimated Elo"],
 elo:["Est. Elo","Estimated absolute Elo under these conditions, with 95% interval"],eloLo:["Elo low"],eloHi:["Elo high"],
 oppElo:["Rival Elo","Opponent’s estimated absolute Elo from the full leaderboard"],
 games:["Games","Select a game count for replays"],w:["Wins"],d:["Draws"],l:["Losses"],record:["W · D · L","Wins, draws and losses. Sorted by wins."],
 scorePct:["Score","Wins plus half the draws divided by games"],depth:["Avg depth","Mean completed search depth in plies"],
 seldepth:["Sel. depth","Mean selective depth in plies"],nodes:["Nodes","Mean positions searched per move"],
 nps:["Nodes/s","Reported nodes divided by elapsed time"],ms:["Avg ms/move","Mean elapsed milliseconds per move, including UCI overhead"],
 plies:["Game plies","Mean number of half-moves per game"],parameters:["Parameters","Deployed neural parameter count"],
 mb:["Deploy MB","Executable, weights and required local libraries in decimal MB"],weightMB:["Weights MB","Serialized weights in decimal MB"],
 peakMiB:["Peak MiB","Peak native process working set in separate timed probes"],
 acpl:["Game ACPL","Mean loss in centipawns on sampled game decisions. Lower is better."],medianCp:["Median cp","Median loss in centipawns"],
 commonACPL:["Shared ACPL","Mean loss on the same 48 boards for every engine"],commonBestPct:["Shared best","Best-move agreement on the common boards"],commonN:["Shared boards","Identical positions per engine"],
 bestPct:["Best move","Share of judged moves matching the judge’s top move"],n:["Judged","Number of decisions reviewed"],
 ge50Pct:["≥ 50 cp","Share of decisions losing at least 50 centipawns"],ge100Pct:["≥ 100 cp"],ge200Pct:["≥ 200 cp"],
 delta:["Δ Elo","Head-to-head Elo advantage from this record. The bar shows the 95% interval."],lo:["Δ low"],hi:["Δ high"],
 oppMs:["Rival ms/move","Opponent’s mean elapsed milliseconds per move"],oppDepth:["Rival depth","Opponent’s mean completed search depth in plies"],oppAcpl:["Rival ACPL","Opponent mean loss"],
 id:["OpenBench ID"],moves:["Moves","Number of moves played by this engine"],horizon:["Forecast","Mean forecast distance in plies"],
 forecasts:["Calls","Mean search prediction calls per move"]
};
const rowFields=["rank","elo","eloLo","eloHi","games","scorePct","winPct","w","d","l","mb","weightMB","peakMiB","parameters","n","acpl","medianCp","bestPct","ge50Pct","ge100Pct","ge200Pct","commonN","commonACPL","commonBestPct","depth","seldepth","nodes","nps","ms","plies","moves","horizon","forecasts"];
const matchFields=["id","games","winPct","scorePct","w","d","l","oppElo","delta","lo","hi","ms","oppMs","depth","oppDepth","acpl","oppAcpl"];
const matchColumns=["name","record","scorePct","games","oppElo","ms","oppMs","depth","oppDepth","winPct","delta","acpl","oppAcpl"];
const matchCaption="Depth averages completed plies. Select a game count for replays.";
const tabs={
 matches:["JEPAfish vs field","scorePct",matchColumns,matchCaption],
 standings:[roundRobin?"Full leaderboard":"Standings",roundRobin?"rank":"elo",["name","elo","scorePct","record","games","ms","depth","acpl","bestPct","mb","parameters"],
    roundRobin?"Estimated absolute Elo from the joint fit, calibrated against Stockfish 19. Ranges show 95% intervals.":"Local Elo includes a 95% interval."],
};
if(matchSets.benchmark.length){
  tabs.benchmark=["Benchmark NNUE","scorePct",matchColumns,matchCaption];
  paths.benchmark=paths.matches;
}
if(matchSets.rivals.length){
  tabs.rivals=["Other matchups","dev",["dev",...matchColumns],matchCaption];
  paths.rivals=paths.matches;
}
tabs.quality=["Move quality","commonACPL",["name","commonACPL","commonBestPct","n","acpl","medianCp","bestPct","ge50Pct","ge100Pct","ge200Pct"],"Shared scores use identical boards. Game scores use each engine’s own games."];
tabs.searches=["Search & size","mb",["name","mb","weightMB","peakMiB","parameters","depth","seldepth","nodes","nps","ms","plies"],"MB measures files on disk. Peak MiB measures resident memory."];
let view="matches",group="All",sort=tabs.matches[1],dir=-1,expanded=null,visible=[];
const isMatch=()=>Object.hasOwn(matchSets,view);
const matchRows=()=>matchSets[view];
const ascFirst=new Set(["name","dev","rank","mb","weightMB","peakMiB","acpl","commonACPL","oppAcpl","ms","oppMs","medianCp","ge50Pct","ge100Pct","ge200Pct"]);
const scoreKey=k=>k==="record"?"w":k;
const label=k=>isMatch()?({name:"Opponent",acpl:"ACPL"}[k]||fields[k][0]):fields[k][0];
const groupList=()=>["All",...["Candidate","Benchmark","External"].filter(g=>data.rows.some(r=>r.group===g))];
const groupNames={All:"All",Candidate:candidateName,Benchmark:"Benchmark NNUE",External:"Other engines"};
const maxDelta=Math.max(1,...allMatches.flatMap(m=>[m.lo,m.hi,m.delta]).filter(Number.isFinite).map(Math.abs))*1.055;
function interval(r){
  if(Number.isFinite(r.sweepBound))return '<span class="bound" title="One-sided 95% bound for a sweep">'+(r.sweepBound<0?"≤ ":"≥ ")+fmt(r.sweepBound)+'</span>';
  if(!Number.isFinite(r.delta))return "—";
  const color=r.lo>0?"w":r.hi<0?"l":"d";
  const pos=x=>50+x/maxDelta*50;
  const has=Number.isFinite(r.lo)&&Number.isFinite(r.hi);
  const line=has?'<div class="interval '+color+'" aria-hidden="true"><i style="left:'+pos(r.lo)+'%;width:'+(pos(r.hi)-pos(r.lo))+'%"></i><b style="left:'+pos(r.delta)+'%"></b></div>':"";
  return '<div title="95% interval '+(range(r.lo,r.hi,1)||"unavailable")+'"><b class="'+color+'">'+signed(r.delta)+'</b>'+line+'</div>';
}
function format(k,r,detail=false){
  const v=r[k];
  if(k==="record")return record(r);
  if(k==="name"||k==="dev")return escapeText(v);
  if(k==="id")return "#"+fmt(v);
  if(!detail&&k==="games"&&v){
    const who=r.dev?r.dev+" vs "+r.name+" · OpenBench #"+r.id:r.name;
    return link(r.url,fmt(v),"Replay "+fmt(v)+" games · "+who)||fmt(v);
  }
  if(!detail&&k==="delta")return interval(r);
  if(v==null)return "—";
  if(k==="elo"&&!detail)return '<span class="elo">'+fmt(v)+'</span>'+sub(range(r.eloLo,r.eloHi)||"—");
  if(["delta","lo","hi"].includes(k))return signed(v);
  if(k.endsWith("Pct")){
    if(k==="scorePct"&&!detail)return '<span class="percent '+(v>50?'w':v<50?'l':'d')+'">'+percent(v)+'</span>';
    return percent(v);
  }
  if(k==="mb"||k==="weightMB")return fmt(v,detail?5:2);
  if(k==="ms"||k==="oppMs")return v>0&&v<.01?"&lt;0.01":fmt(v,detail?3:v<1?2:1);
  if(["depth","oppDepth","seldepth","plies","horizon","forecasts","peakMiB","acpl","commonACPL","oppAcpl","medianCp"].includes(k))return fmt(v,detail?2:1);
  if(!detail&&(k==="nodes"||k==="nps"))return '<span title="'+fmt(v)+'">'+short(v)+'</span>';
  return fmt(v);
}
function details(r){
  const engine=players.get(r.name);
  const metrics=(isMatch()?matchFields:rowFields).map(k=>'<div><dt>'+label(k)+'</dt><dd>'+format(k,r,true)+'</dd></div>').join("");
  const notes=[r.notes&&isMatch()?r.name+" · "+r.notes:r.notes];
  if(r.verified===true)notes.push("Replay audit passed.");
  if(Array.isArray(r.acplCI))notes.push("ACPL 95% interval "+range(...r.acplCI.slice(0,2),2)+" cp.");
  const source=engine?.source==="engine/README.md"?"https://github.com/Justin-Diamond/JEPAfish/blob/main/engine/README.md":engine?.source;
  const links=link(r.url,isMatch()?"Replay match #"+r.id:"Browse games")+link(source,isMatch()?"Opponent source":"Source");
  const title=isMatch()?r.dev+" vs "+r.name:r.name;
  return '<article><div class="inline"><h2>'+escapeText(title)+'</h2><div class="cta">'+links+'</div></div><dl>'+metrics+'</dl><p>'+escapeText(notes.filter(Boolean).join(" "))+'</p></article>';
}
function updateControls(){
  $("views").innerHTML=Object.entries(tabs).map(([k,v])=>'<button data-view="'+k+'" aria-pressed="'+(view===k)+'">'+icon(k)+v[0]+'</button>').join("");
  const overview=fmt(data.rows.length)+" engines · "+fmt(allMatches.length)+" pairings · "+fmt(gameCount)+" games";
  const subjects={
    matches:"JEPAfish against every opponent",
    benchmark:"Benchmark NNUE against the other engines",
    rivals:"Matches between the remaining engines"
  };
  const perspective={
    matches:"Records and averages are for JEPAfish unless marked Rival.",
    benchmark:"Records and averages are for Benchmark NNUE unless marked Rival. Its JEPAfish match is in the first tab.",
    rivals:"Records and averages are for the first engine. Rival columns show the opponent."
  };
  $("filters").hidden=isMatch();
  $("summary").hidden=!isMatch();
  if(isMatch()){
    const groupGames=matchRows().reduce((n,m)=>n+m.games,0);
    $("summary").innerHTML=subjects[view]+'<small>'+fmt(matchRows().length)+' pairings · '+fmt(groupGames)+' games</small>';
  }else{
    $("filters").innerHTML=groupList().map(g=>'<button data-group="'+g+'" aria-pressed="'+(g===group)+'">'+(g==="All"?"":'<i class="dot '+g+'"></i>')+escapeText(groupNames[g])+'</button>').join("");
  }
  $("query").placeholder=view==="rivals"?"Search either engine":isMatch()?"Search opponents":"Search engines";
  $("query").setAttribute("aria-label",$("query").placeholder);
  $("perspective").textContent=isMatch()?perspective[view]:roundRobin?overview:"Summary by engine. See the method for the scope of each record.";
  $("caption").textContent=tabs[view][3];
}
function totalRow(columns){
  if(view!=="matches"||!roundRobin||!candidate?.games)return "";
  const title='<span class="summary">'+escapeText(candidateName)+'<small class="totals-label">All opponents</small></span>';
  return '<tr class="main-row candidate">'+columns.map(k=>'<td>'+(k==="name"?title:format(k,candidate))+'</td>').join("")+'</tr>';
}
function renderRows(reset=true){
  const query=$("query").value.trim().toLowerCase(),all=isMatch()?matchRows():data.rows;
  visible=all.filter(r=>(group==="All"||r.group===group)&&(
    r.name.toLowerCase().includes(query)||(view==="rivals"&&r.dev.toLowerCase().includes(query))));
  const key=scoreKey(sort);
  visible.sort((a,b)=>{
    if(a[key]==null&&b[key]!=null)return 1;
    if(a[key]!=null&&b[key]==null)return -1;
    const cmp=key==="name"||key==="dev"?a[key].localeCompare(b[key],"en",{numeric:true}):a[key]-b[key];
    return dir*cmp||a.name.localeCompare(b.name);
  });
  const columns=tabs[view][2];
  const opponentClass=k=>view==="rivals"&&k==="name"?' class="opponent"':k.startsWith("opp")?' class="rival-stat"':"";
  $("count").textContent=fmt(visible.length)+" of "+fmt(all.length)+(isMatch()?" matches":" engines");
  $("download").disabled=!visible.length;
  $("head").innerHTML="<tr>"+columns.map(k=>'<th scope="col"'+opponentClass(k)+(sort===k?' aria-sort="'+(dir<0?"descending":"ascending")+'"':"")+'><button data-key="'+k+'" title="'+escapeText(fields[k][1]||label(k))+'">'+label(k)+icon(k===sort?"arrow":"sort")+'</button></th>').join("")+"</tr>";
  $("total").innerHTML=totalRow(columns);
  $("entries").innerHTML=visible.map((r,i)=>{
    const open=expanded===r;
    const rank=!isMatch()&&r.rank?'<span class="rank">#'+fmt(r.rank)+'</span>':"";
    const who=isMatch()?r.dev+" vs "+r.name:r.name;
    const badge=isMatch()?"":'<i class="dot '+escapeText(r.group)+'"></i>';
    const button='<button class="identity" data-row="'+i+'" aria-label="Details for '+escapeText(who)+'" aria-expanded="'+open+'">'+icon("expand")+rank+badge+'<span class="name">'+escapeText(r[columns[0]])+'</span></button>';
    return '<tr class="main-row '+(r.group==="Candidate"?"candidate ":"")+(open?"expanded":"")+'">'+columns.map((k,j)=>'<td'+opponentClass(k)+'>'+(j===0?button:format(k,r))+'</td>').join("")+'</tr>'+
      (open?'<tr class="detail"><td colspan="'+columns.length+'">'+details(r)+'</td></tr>':"");
  }).join("");
  $("empty").hidden=visible.length>0;
  if(reset)$("scroll").scrollTop=0;
  adjustWidth();
}
function adjustWidth(){
  $("scroll").style.setProperty("--scroll-width",$("scroll").clientWidth+"px");
}
function exportRows(){
  const keys=isMatch()?["dev","name","group",...matchFields,"sweepBound","n","oppN","verified","url","notes"]:["name","group",...rowFields,"url","source","notes"];
  const cell=v=>{
    let s=String(v??"");
    if(typeof v==="string"&&/^\s*[=+\-@]/.test(s))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  const lines=[keys.join(","),...visible.map(r=>keys.map(k=>cell(r[k])).join(","))];
  const url=URL.createObjectURL(new Blob(["\ufeff"+lines.join("\r\n")],{type:"text/csv;charset=utf-8"}));
  const a=document.createElement("a");a.download="championship-"+view+".csv";a.href=url;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function changeView(next){
  view=next;group="All";sort=tabs[next][1];dir=ascFirst.has(sort)?1:-1;expanded=null;
  $("query").value="";
  $("scroll").scrollLeft=0;
  updateControls();renderRows();
  $("views").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
}
$("views").onclick=e=>{const b=e.target.closest("button");if(b)changeView(b.dataset.view);};
$("filters").onclick=e=>{
  const b=e.target.closest("button");if(!b)return;
  group=b.dataset.group;expanded=null;
  $("filters").querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",x===b));
  renderRows();
};
$("head").onclick=e=>{
  const b=e.target.closest("button");if(!b)return;
  const k=b.dataset.key;
  dir=k===sort?-dir:ascFirst.has(k)?1:-1;
  sort=k;renderRows();
  $("head").querySelector('[aria-sort] button').focus({preventScroll:true});
};
$("entries").onclick=e=>{
  const b=e.target.closest("[data-row]");if(!b)return;
  const i=Number(b.dataset.row);expanded=expanded===visible[i]?null:visible[i];renderRows(false);
  const btn=$("entries").querySelector('[data-row="'+i+'"]');btn.focus({preventScroll:true});
  const box=$("scroll"),row=btn.closest("tr"),end=expanded?row.nextElementSibling:row;
  const bottom=end.getBoundingClientRect().bottom-box.getBoundingClientRect().bottom;
  const above=row.getBoundingClientRect().top-box.getBoundingClientRect().top-42;
  if(above<0||bottom>0)box.scrollTop+=Math.min(above,Math.max(0,bottom+12));
};
$("query").oninput=()=>{expanded=null;renderRows();};
$("reset").onclick=()=>{group="All";$("query").value="";expanded=null;updateControls();renderRows();$("query").focus();};
$("method").onclick=$("method2").onclick=()=>$("help").showModal();
$("close").onclick=()=>$("help").close();
$("help").onclick=e=>{if(e.target===$("help")){const b=e.target.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)$("help").close();}};
$("download").onclick=exportRows;
$("score-method").textContent=roundRobin?
  "In the full leaderboard every engine’s record covers all its tournament games. Each pairing appears once in the match tables. The first tab covers every JEPAfish match, the Benchmark NNUE tab covers its remaining opponents and Other matchups covers the rest.":
  "This archived comparison uses separate match and summary records. The study notes describe each group.";
$("rating-method").textContent=roundRobin?
  "We estimate absolute Elo for the whole field in one Bradley–Terry fit. To stabilize extreme scores, the fit adds one draw per player spread across all opponents. The raw records and scores use only played games. Separate Stockfish 19 matches anchor the mean rating of JEPAfish and Benchmark NNUE. Ratings apply to this machine and time control.":
  "Local Elo estimates depend on these opponents and conditions. See the study notes for the calibration.";
for(const id of ["searchbox","method","download","close"])$(id).insertAdjacentHTML("afterbegin",icon(id==="searchbox"?"search":id));
if(data.notes.length)$("study-notes").innerHTML="<h3>Study notes</h3><ul>"+data.notes.map(note=>"<li>"+escapeText(note)+"</li>").join("")+"</ul>";
document.querySelector(".title").textContent=(data.title||"Engine championship").replace(/^JEPAfish\s*[|·-]\s*/i,"")+(data.final===false?" · Snapshot":"");
window.addEventListener("resize",adjustWidth);
hero();updateControls();renderRows();
if($("review-mark"))$("review-mark").src=$("mark").src;
for(const a of document.querySelectorAll('.story a[href^="#"]'))if(!$(a.hash.slice(1)))a.hidden=true;
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
