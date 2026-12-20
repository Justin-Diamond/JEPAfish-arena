"""Compare rules and hybrid static evaluation on identical positions and node budgets."""
import argparse
from contextlib import ExitStack
import json
import chess.engine
import numpy as np
from presearch_quality import ROOT, BUDGET, JUDGE_NODES, SEED, BOOT, OPTIONS, STOCKFISH, evaluate, hash_file, loss

PANEL = ROOT / "runs/super384/quality.json"
SOURCE = ROOT / "runs/single/controls384_four.json"
EXEC = ROOT / "engine/classical384.exe"
FIXED = ROOT / "engine/super384.exe"
NET = ROOT / "models/benchmark384-million/benchmark.nnue"
DEST = ROOT / "runs/super384/rules-panel.json"
NAMES = ["Classical Benchmark", "Super Benchmark NNUE", "Fixed window", "Super JEPAfish"]

def measure(base, extra):
    result = []
    with ExitStack() as stack:
        def launch(path, options):
            p = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(path), cwd=str(path.parent), timeout=90))
            p.configure(options)
            return p
        sf = launch(STOCKFISH, OPTIONS)
        assert sf.id["name"] == "Stockfish 19"
        players = [launch(EXEC,{"Hash":16}), launch(FIXED,{"Hash":16,"Model":str(NET),"Mode":"fixed"})]
        for i,(src,ref) in enumerate(zip(base,extra,strict=True)):
            assert src["fen"] == ref["fen"] and src["best"]==ref["best"]
            b = chess.Board(src["fen"])
            row = dict(fen=src["fen"],best=src["best"],judge={**src["judge"],**ref["judge"]},players={})
            for j in (i%2,1-i%2):
                r = players[j].play(b, chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
                m = r.move.uci()
                data = json.loads(r.info["string"].removeprefix("jepa "))
                assert data["mode"]==("classical","fixed")[j] and data["windowCp"]==40 and not data["predictions"]
                if j==0:
                    assert data["rulesCp"]==src["players"]["fixed"]["blendCp"][1] and "blendCp" not in data
                else:
                    assert data["blendCp"]==ref["players"]["benchmark384"]["blend_cp"]
                if m not in row["judge"]:
                    row["judge"][m]=evaluate(sf,b,JUDGE_NODES,r.move)
                row["players"][NAMES[j]]=dict(move=m,nodes=r.info["nodes"],depth=r.info["depth"],**loss(row,m))
            for mode,name in zip(("fixed","super"),NAMES[2:]):
                row["players"][name]={k:src["players"][mode][k] for k in ("move","nodes","depth","match","loss_cp")}
            result.append(row)
            if (i+1)%50==0: print(i+1,"positions",flush=True)
    return result

def summarize(rows,base):
    assert len(rows)==500 and len(set(r["fen"] for r in rows))==500
    indices = np.random.default_rng(SEED).integers(500,size=(BOOT,500))
    results = {}
    for row,ref in zip(rows,base,strict=True):
        assert row["best"]==ref["best"] and row["fen"]==ref["fen"]
        for p in row["players"].values():
            assert 0<p["nodes"]<=BUDGET and chess.Board(row["fen"]).parse_uci(p["move"])
            check=loss(row,p["move"])
            assert all(p[k]==check[k] for k in ("match","loss_cp"))
    def values(name,k): return np.array([r["players"][name][k] for r in rows])
    for name in NAMES:
        acpl=values(name,"loss_cp")
        diff=acpl-values(NAMES[0],"loss_cp")
        results[name]=dict(acpl=float(acpl.mean()), depth=float(values(name,"depth").mean()),
                           best=float(100*values(name,"match").mean()),delta=float(diff.mean()),
                           delta95=np.quantile(diff[indices].mean(axis=1),[.025,.975]).round(4).tolist())
    return results

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    base=json.loads(PANEL.read_bytes())
    assert base["budget"]==BUDGET==16000 and base["judgeNodes"]==JUDGE_NODES==60000
    provenance={p.name:hash_file(p) for p in (EXEC,FIXED,NET,PANEL,SOURCE,STOCKFISH)}
    if args.check:
        saved=json.loads(DEST.read_bytes())
        assert saved["hashes"]==provenance
        summary=summarize(saved["boards"],base["boards"])
        assert summary==saved["means"]
    else:
        rows=measure(base["boards"],json.loads(SOURCE.read_bytes())["boards"])
        summary=summarize(rows,base["boards"])
        DEST.write_text(json.dumps(dict(hashes=provenance,means=summary,boards=rows),ensure_ascii=False)+"\n",encoding="utf8")
    print(summary)
