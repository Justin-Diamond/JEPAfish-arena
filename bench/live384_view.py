"""Build the offline 384 comparison or verify an extracted copy without OpenBench."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import tempfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"runs/single"
IDS=range(493,497)
FILES=("Live384.html","live384.csv","live384.pgn")
MODELS=ROOT/"models/presearch384"
BOOK=ROOT/"bench/target400.txt"
ARMS={
    "Shared adaptive order":("ordering","shared384",400),
    "Shared score correction":("foresight","shared384",400),
    "Shared fixed 6":("order6","shared384",200),
    "Three adaptive order":("ordering","three384",200),
}
TITLE="384 · Live forecasts and search"
NOTES="""
<p>Both players use the same 384-activation evaluator, trained on 48,000 games with twelve named concepts per side.
Each has one thread, 16 MiB of hash and 26 ms per move. Each opening is played twice with colors reversed.
The two 400-game comparisons use 200 opening pairs. The two 200-game comparisons use their first 100 pairs.</p>
<p>Ordering changes the search priority of quiet moves at the root without changing their evaluation.
Score correction forecasts from each legal candidate and can adjust its root score by up to 16 centipawns.
Each test compares one of these settings with live forecasts disabled. The disabled player can still
show a diagnostic forecast in the replay.</p>
<p>Adaptive settings forecast four plies in check, when a promotion is available or when at least four captures are possible.
Otherwise they use eight plies with zero or one capture and six with two or three.
Shared fixed 6 always uses six. One shared predictor stores 49,600 coefficients.
Three specialists store 148,800 and select one predictor per search.
The forecast horizon is independent of completed alpha-beta depth.</p>
<p><a href="live384.csv" download>Match statistics</a> · <a href="live384.pgn" download>All 1,200 games</a></p>
"""


def build():
    import single_viewer as viewer
    previous=viewer.NOTES,viewer.template
    def page():
        return previous[1]().replace("Forecasts and evaluator width",TITLE).replace(
            "The correction for the played move uses a separate",
            "Only the score correction experiment adds a bonus or penalty from a separate")
    viewer.NOTES,viewer.template=NOTES,page
    try:
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            d=Path(tmp)
            viewer.build(IDS,d)
            check(d)
            for old,new in zip(("Matches.html","results.csv","games.pgn"),FILES):
                (d/old).replace(OUT/new)
    finally:
        viewer.NOTES,viewer.template=previous


def schedule():
    starts=[line.split("|",1)[0].strip() for line in BOOK.read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.startswith("#")]
    random.Random(6512).shuffle(starts)
    return starts


def verify_row(row,records):
    i=int(row["id"])
    match=json.loads((ROOT/f"runs/match-{i}.json").read_bytes())
    cfg,r=match["config"],match["results"]
    mode,stem,n=ARMS[row["dev"]]
    assert not r["error"] and r["id"]==i
    assert n==int(row["games"])==cfg["games"]==r["games"]==2*len(match["pairs"])==len(records)
    assert cfg["engine"]=="jepa-order384.exe" and cfg["book"]==BOOK.name
    assert cfg["seed"]==6512 and cfg["jobs"]==12 and cfg["hash"]==16
    assert cfg["max_plies"]==300 and cfg["no_adjudication"]
    assert row["tc"]==r["tc"]==cfg["tc"]==cfg["base_tc"]=="MT=26"
    assert cfg["dev_mode"]==mode and cfg["base_mode"]=="tuned"
    assert cfg["dev_model"]==stem+".nnue" and cfg["base_model"]=="shared384.nnue"
    assert row["base"]=="384 forecast off"
    assert match["openings"]==schedule()[:n//2]==[q["opening"] for q in match["pairs"]]
    paths={"book":BOOK,"engine":ROOT/"engine"/cfg["engine"]}
    for side in ("dev","base"):
        assert row[side]==r[side]==cfg[side+"_label"] and not cfg[side+"_engine"]
        net=MODELS/cfg[side+"_model"]
        assert net.read_bytes()==(ROOT/"models/named/dozen384.nnue").read_bytes()
        paths[side]=net
        paths[side+"_pred"]=net.with_suffix(".nnue.pred")
        moves=int(row[side+"_moves"])
        assert sum(q[side+"_nodes"] for q in match["pairs"])==round(float(row[side+"_nodes"])*moves)
        horizons=[int(row[f"{side}_h{h}"]) for h in (4,6,8)]
        if side=="dev":
            assert sum(horizons)==moves and float(row["dev_mean_calls"])>0
            if mode=="order6": assert horizons==[0,moves,0]
            if mode!="foresight": assert float(row["dev_mean_abs_bias_cp"])==0
        else:
            assert sum(horizons)==0 and float(row["base_mean_calls"])==0
    assert {k:sha256(v.read_bytes()).hexdigest() for k,v in paths.items()}==match["sha256"]
    scores=Counter()
    for number,game in enumerate(records,1):
        assert int(game["Round"])==number and game["SearchLimit"]==r["tc"]
        assert game["Opening"]==match["openings"][(number-1)//2]
        colors=(r["dev"],r["base"]) if number%2 else (r["base"],r["dev"])
        assert (game["White"],game["Black"])==colors
        value={"1-0":1,"0-1":0,"1/2-1/2":.5}[game["Result"]]
        scores[value if number%2 else 1-value]+=1
    for key,points in (("wins",1),("draws",.5),("losses",0)):
        assert int(row[key])==r[key]==scores[points]


def check(staging=None):
    html,stats,pgn=(OUT/name for name in FILES) if staging is None else (
        staging/"Matches.html",staging/"results.csv",staging/"games.pgn")
    assert TITLE in html.read_text(encoding="utf8")
    with stats.open(encoding="utf-8-sig",newline="") as src:
        rows=list(csv.DictReader(src))
    assert len(rows)==len(IDS) and {int(row["id"]) for row in rows}==set(IDS)
    assert {row["dev"] for row in rows}==set(ARMS)
    records={i:[] for i in IDS}
    for block in pgn.read_text(encoding="utf-8-sig").split('[Event "OpenBench ')[1:]:
        i=int(block.partition('"')[0])
        records[i].append(dict(re.findall(r'^\[(\w+) "([^"]*)"\]$',block.split("\n\n",1)[0],re.M)))
    for row in rows:
        i=int(row["id"])
        verify_row(row,records[i])
        if staging is None:
            assert f"#{i} verified {len(records[i])} legal games" in (OUT/f"audit-{i}.txt").read_text(encoding="utf8")
    assert sum(map(len,records.values()))==1200
    print("Verified 4 matches, 1,200 games." if staging is None else "Built 4 matches, 1,200 games. Run --check after the audits.")
    return {int(row["id"]):row for row in rows}


if __name__=="__main__":
    if not __debug__: raise RuntimeError("Enable Python assertions for verification")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    if p.parse_args().check: check()
    else: build()
