"""Rebuild the offline 520/712 study from the completed OpenBench replay logs."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import tempfile
import single_viewer as viewer
from single_report import ROOT, OUT, read

IDS=range(471,483)
PGN=OUT/"trials.pgn"
CSV=OUT/"trials.csv"
HTML=OUT/"Trials.html"


def verify(row):
    i=int(row["id"])
    match=read(ROOT/f"runs/match-{i}.json")
    cfg,r=match["config"],match["results"]
    assert i==r["id"] and not r["error"] and int(row["games"])==r["games"]==cfg["games"]==200
    assert len(match["pairs"])==100 and cfg["no_adjudication"] and cfg["max_plies"]==300
    for key in ("wins","draws","losses"):
        assert int(row[key])==r[key]
    assert cfg["hash"]==16 and cfg["jobs"]==12
    assert r["tc"]==cfg["tc"]==cfg["base_tc"]==("N=16000" if i==477 else "MT=26")
    assert f"#{i} verified 200 legal games" in (OUT/f"audit-{i}.txt").read_text(encoding="utf8")
    p={"book":ROOT/"bench"/cfg["book"],"engine":ROOT/"engine"/cfg["engine"]}
    for side in ("dev","base"):
        assert row[side]==r[side]
        total=sum(q[side+"_nodes"] for q in match["pairs"])
        assert total==round(float(row[side+"_nodes"])*int(row[side+"_moves"]))
        if cfg[side+"_engine"]:
            assert side=="base" and i in (476,477,478) and cfg["base_config"]["Mode"]=="tuned"
            assert cfg["base_config"]["Model"]=="../models/named/structure-nq.nnue"
            p[side]=ROOT/"engine/jepa-520.exe"
            p["base_Model"]=ROOT/"models/named/structure-nq.nnue"
        else:
            p[side]=ROOT/"models"/("presearch" if i>=479 else "named")/cfg[side+"_model"]
            if i>=479:
                p[side+"_pred"]=p[side].with_suffix(".nnue.pred")
                assert p[side].read_bytes()==(ROOT/"models/named/structure-nq.nnue").read_bytes()
                assert cfg[side+"_mode"]==("ordering" if side=="dev" else {479:"tuned",480:"order6",481:"ordering",482:"foresight"}[i])
            else:
                assert cfg[side+"_mode"]=="tuned"
    assert {k:sha256(f.read_bytes()).hexdigest() for k,f in p.items()}==match["sha256"]
    assert match["openings"]==read(ROOT/"runs/match-470.json")["openings"]


def check():
    with CSV.open(encoding="utf-8-sig") as f:
        rows={int(r["id"]):r for r in csv.DictReader(f)}
    assert set(rows)==set(IDS)
    assert PGN.read_text(encoding="utf8").count('[Event "OpenBench ')==200*len(IDS)
    for r in rows.values(): verify(r)
    return rows


def build(ids):
    viewer.NOTES="""
    <p><a href="Pieces.html">Inspect the ten concepts on a board</a> · <a href="trials.pgn">Download the games</a></p>
    <p>All models trained on the same 48,000 games. The ten-concept control has separate doubled, isolated and passed pawn labels. Merged pawns combines them into one score. Knight and queen refer to knight centrality and queen mobility. Both are active in the width and ordering trials.</p>
    <p>Joint training lets every feature receive value and predictive gradients. The predictive 712 directs 200 activations to learn exclusively through prediction and a variance penalty. All still feed the value readout.</p>
    <p>Ordering runs the predictor for quiet candidates at the root and changes their priority only. The comparison with score adjustment tests the existing centipawn correction on all candidates. Fixed 6 uses six plies. Adaptive uses four in check, with a promotion or four or more captures, eight for at most one capture otherwise, and six for the rest. The displayed forecast horizon is independent of search depth.</p>
    <p>The replays show the original four concept readings where UCI recorded them. A dash marks missing telemetry. Off disables live influence. A forecast may still be displayed for inspection.</p>
    """
    template=viewer.template
    def page():
        return template().replace("Forecasts and evaluator width","Concepts, width and move ordering").replace(
            "The correction for the played move uses a separate","Score adjustment uses a separate")
    viewer.template=page
    try:
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            d=Path(tmp)
            viewer.build(ids,d)
            for old,new in [("Matches.html",HTML),("games.pgn",PGN),("results.csv",CSV)]:
                (d/old).replace(new)
    finally:
        viewer.template=template


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    if args.check: print("Verified",len(check()),"matches.")
    else: build(IDS)
