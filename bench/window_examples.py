"""Recover full search lines for every changed decision on the matched 500-board panel."""
import argparse
import json
from contextlib import ExitStack
import chess.engine
from super384_quality import ROOT, OUT, BUDGET, EXE, NET, PRED, hash_file, loss

DEST=ROOT/"window-examples.json"

def examples():
    data=json.loads(OUT.read_bytes())
    for p in (EXE,NET,PRED):
        assert hash_file(p)==data["hashes"][p.relative_to(ROOT).as_posix()]
    assert len(data["boards"])==500 and data["budget"]==BUDGET==16000
    examples=[]
    with ExitStack() as stack:
        players={}
        for k in ("super","fixed"):
            p=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(EXE),cwd=str(EXE.parent),timeout=30))
            p.configure({"Hash":16,"Threads":1,"Mode":k,"Model":str(NET)})
            players[k]=p
        for source in data["boards"]:
            same=source["players"]
            if same["super"]["move"]==same["fixed"]["move"]:
                continue
            b=chess.Board(source["fen"])
            entry=dict(id=source["source"],fen=b.fen(),best=b.san(chess.Move.from_uci(source["best"]["move"])))
            for k,out in (("super","adaptive"),("fixed","fixed")):
                ref=same[k]
                answer=players[k].play(b,chess.engine.Limit(nodes=BUDGET),game=object(),info=chess.engine.INFO_ALL)
                info=answer.info
                meta=json.loads(info["string"].removeprefix("jepa "))
                assert answer.move.uci()==ref["move"] and info["pv"][0]==answer.move
                assert all(meta[t]==ref[t] for t in ("windowCp","attempts","retries","blendCp","predictions","driftMse"))
                assert all(info[t]==ref[t] for t in ("nodes","depth"))
                assert loss(source,ref["move"])["loss_cp"]==ref["loss_cp"]
                entry[out]=dict(move=b.san(answer.move),loss=ref["loss_cp"],depth=ref["depth"],
                                retries=ref["retries"],attempts=ref["attempts"],width=ref["windowCp"],
                                pv=[m.uci() for m in info["pv"]])
            assert same["super"]["blendCp"]==same["fixed"]["blendCp"]
            entry.update(drift=same["super"]["driftMse"],blend=same["super"]["blendCp"])
            examples.append(entry)
    assert len(examples)==7
    assert sum(r["adaptive"]["loss"]-r["fixed"]["loss"] for r in examples)==625
    return examples

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    rows=examples()
    if parser.parse_args().check:
        assert rows==json.loads(DEST.read_bytes())
    else:
        DEST.write_text(json.dumps(rows,indent=2)+"\n",encoding="utf8")
    print(len(rows),"changed decisions verified at",BUDGET,"nodes.")
