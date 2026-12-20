"""Export and audit all 12-concept local matches and comparative evidence."""
import argparse
import csv
from hashlib import sha256
import tempfile

import single_viewer as viewer
from single_report import ROOT, OUT, read

IDS=range(483,493)
FILES=('Dozen.html','dozen.csv','dozen.pgn')
def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build():
    viewer.NOTES="""
    <p>Each model was trained on the same 48,000 games. The opening suite reverses colors. Trials use 26 ms per move with a 16 MiB hash per player. Trials 483–486 compare the previous merged-pawn evaluator or live predictors with the new 520. Trial 487 is the direct comparison between the two grid CNNs. Trials 488–492 test score adjustment and width.</p>
    <p>The incremental 520 uses 12 named units per side. The prior ten combined three pawn terms into one. The replay shows the four native readouts where recorded. External engines report search statistics only. Open Positional Concepts in the main Arena for all twelve comparisons.</p>
    <p>Adaptive order uses one shared network at four, six or eight plies for quiet candidates. Six-ply order locks that same network at six. Three heads uses separate weights per horizon. Ordering leaves the alpha-beta scores alone. Score adjustment can change a candidate by up to 16 cp. Forecast off disables any live use in move choice.</p>"""
    template=viewer.template
    def page():
        return template().replace("Forecasts and evaluator width","Twelve concepts · Search and size").replace(
            "The correction for the played move uses a separate","Score adjustment uses a separate")
    viewer.template=page
    try:
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            from pathlib import Path
            d=Path(tmp)
            viewer.build(IDS,d)
            for old,new in zip(("Matches.html","results.csv","games.pgn"),FILES):
                (d/old).replace(OUT/new)
    finally:
        viewer.template=template


def check():
    with (OUT/FILES[1]).open(encoding="utf-8-sig") as f:
        rows={int(r["id"]):r for r in csv.DictReader(f)}
    assert set(rows)==set(IDS)
    assert (OUT/FILES[2]).read_text(encoding="utf8").count('[Event "OpenBench ')==1620
    for i,row in rows.items():
        match=read(ROOT/f"runs/match-{i}.json")
        cfg,r=match["config"],match["results"]
        n=100 if i==487 else 60 if i in (491,492) else 200
        assert cfg["games"]==r["games"]==int(row["games"])==2*len(match["pairs"])==n
        assert cfg["jobs"]==(2 if i==487 else 12) and not r["error"] and i==r["id"]
        assert cfg["hash"]==16 and cfg["max_plies"]==300 and cfg["no_adjudication"]
        assert r["tc"]==cfg["tc"]==cfg["base_tc"]=="MT=26"
        for key in ("wins","draws","losses"): assert int(row[key])==r[key]
        assert f"#{i} verified {n} legal games" in (OUT/f"audit-{i}.txt").read_text(encoding="utf8")
        paths={"book":ROOT/"bench"/cfg["book"]}
        if cfg["engine"]: paths["engine"]=ROOT/"engine"/cfg["engine"]
        for side in ("dev","base"):
            assert row[side]==r[side]
            total=sum(q[side+"_nodes"] for q in match["pairs"])
            assert total==round(float(row[side+"_nodes"])*int(row[side+"_moves"]))
            if cfg[side+"_engine"]:
                paths[side]=ROOT/"engine"/cfg[side+"_engine"]
                opt=cfg[side+"_config"]
                if "EvalFile" in opt:
                    assert opt["Mode"]=="blended"
                    paths[side+"_EvalFile"]=paths[side].parent/opt["EvalFile"]
                else:
                    assert opt["Mode"]=="tuned"
                    paths[side+"_Model"]=paths[side].parent/opt["Model"]
            else:
                live=cfg["engine"]=="jepa-presearch.exe"
                paths[side]=ROOT/"models"/("presearch12" if live else "named")/cfg[side+"_model"]
                if live:
                    paths[side+"_pred"]=paths[side].with_suffix(".nnue.pred")
                    assert paths[side].read_bytes()==(ROOT/"models/named/dozen.nnue").read_bytes()
                else: assert cfg[side+"_mode"]=="tuned"
        assert {k:digest(v) for k,v in paths.items()}==match["sha256"],i
        assert match["openings"]==read(ROOT/"runs/match-470.json")["openings"][:n//2]
    print("Verified",len(rows),"matches, 1620 games")
    return rows


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    if cli.parse_args().check: check()
    else: build()
