"""Compare the six-ply policy against search without it, at equal node caps."""
from contextlib import ExitStack
import json
from pathlib import Path
import chess
import chess.engine
from acpl import CAP, OPTIONS, ROOT, STOCKFISH, evaluate, hash_file
from influence import NODES, query
from move_quality import BUDGET, MARGIN, save, summary
from speed import start


def run():
    source=ROOT/"bench/move_quality.json"
    engine=ROOT/"engine/jepa-delta.exe"
    model=ROOT/"models/scale/delta6.nnue"
    files=(source,engine,model,model.with_suffix(".nnue.policy"),STOCKFISH,Path(__file__))
    hashes={p.name:hash_file(p) for p in files}
    inputs=json.loads(source.read_bytes())["boards"][:500]
    assert len({p["fen"] for p in inputs})==500
    rows=[]
    modes=("tuned","policy")
    with ExitStack() as stack:
        players=[start(stack,engine,model,m,16) for m in modes]
        judge=stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent)))
        assert judge.id["name"]=="Stockfish 19"
        judge.configure(OPTIONS)
        for pos in inputs:
            board=chess.Board(pos["fen"])
            choices=[query(p,board,m,False) for p,m in zip(players,modes)]
            row={k:pos[k] for k in ("fen","source","ply")}
            row.update(moves=[s["move"] for s in choices],depths=[s["depth"] for s in choices],
                       nodes=[s["nodes"] for s in choices])
            if len(set(row["moves"]))>1:
                row["judge"]={m:evaluate(judge,board,BUDGET,chess.Move.from_uci(m))
                              for m in sorted(row["moves"])}
            rows.append(row)
            if len(rows)%100==0:
                print(len(rows), flush=True)
    assert hashes=={p.name:hash_file(p) for p in files}
    stats=dict(summary(rows,0,1), earlier="off",later="delta6")
    result=dict(positions=len(rows),source_games=len({r["source"] for r in rows}),
                sha256=hashes,sample="bench/move_quality.json boards[0:500]",player_nodes=NODES,
                judge="Stockfish 19",judge_nodes=BUDGET,judge_options=OPTIONS,threshold=MARGIN,
                cap=CAP,summary=stats,boards=rows)
    save(ROOT/"runs/scale/quality.json",result)
    print(stats,flush=True)


if __name__=="__main__":
    run()
