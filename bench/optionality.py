"""One frozen-encoder readout for top-five move optionality. Run from the project root."""
from itertools import islice
import json
import os
import random
from time import monotonic

for var in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[var]="1"

import chess
import chess.engine
import numpy as np
from acpl import ROOT, STOCKFISH, OPTIONS, hash_file
from common import ANNOTATION

SEED=52065
DEPTH=6
MODEL=ROOT/"models/named/structure-p.nnue"
OUT=ROOT/"runs/single/optionality.json"


def sample():
    rng=random.Random(SEED)
    with (ROOT/"data/lines.txt").open(encoding="utf8") as f:
        lines=list(islice(f,50000))
    assert len(lines)==50000
    rows=[]
    seen=set()
    for mode,lo,hi,count in (("train",2000,50000,1000),("validation",0,2000,300)):
        order=list(range(lo,hi))
        rng.shuffle(order)
        for n in range(count):
            # Balance side and thirds of each game's eligible interval, without judge scores.
            stage=(n//2)%3
            turn=n%2==0
            while order:
                ix=order.pop()
                moves=ANNOTATION.findall(lines[ix])
                plies=range(10,len(moves)-4)
                a,b=len(plies)*stage//3,len(plies)*(stage+1)//3
                candidates=[p for p in plies[a:b] if (p%2==0)==turn]
                if not candidates:
                    continue
                ply=rng.choice(candidates)
                board=chess.Board()
                try:
                    for k,black,san,_ in moves[:ply]:
                        if board.fullmove_number!=int(k) or board.turn==bool(black):
                            raise ValueError
                        board.push_san(san)
                    before=board.copy(stack=False)
                    move=board.push_san(moves[ply][2])
                except ValueError:
                    continue
                if before.is_game_over() or board.is_game_over():
                    continue
                keys={(p.board_fen(),p.turn) for p in (before,board)}
                if seen.intersection(keys):
                    continue
                seen.update(keys)
                rows.append(dict(split=mode,game=ix+1,third=stage+1,ply=ply,fen=before.fen(),
                                 move=move.uci(),next_fen=board.fen()))
                break
            else:
                raise ValueError("Not enough distinct games")
    assert len({r["game"] for r in rows})==1300
    return rows


def label(sf,fen):
    board=chess.Board(fen)
    legal=board.legal_moves.count()
    k=min(5,legal)
    infos=sf.analyse(board,chess.engine.Limit(depth=DEPTH),multipv=k,game=object(),
                     info=chess.engine.INFO_SCORE|chess.engine.INFO_BASIC|chess.engine.INFO_PV)
    assert len(infos)==k and all(r["depth"]==DEPTH and r["multipv"]==j+1 for j,r in enumerate(infos))
    moves=[r["pv"][0] for r in infos]
    assert len(set(moves))==k and all(m in board.legal_moves for m in moves)
    cp=[r["score"].pov(board.turn).score(mate_score=100000) for r in infos]
    assert cp==sorted(cp,reverse=True), (fen,cp)
    gaps=[cp[0]-score for score in cp]
    return dict(legal=legal,top=[m.uci() for m in moves],score_cp=cp,
                within50=sum(g<=50 for g in gaps),
                sharpness=1-sum(max(0,1-g/100) for g in gaps[1:])/4)


def readings(rows):
    assert hash_file(MODEL)==json.loads(MODEL.with_suffix(".json").read_bytes())["sha256"]
    w=np.fromfile(MODEL,dtype="<f4").astype(float)
    assert w.size==204629
    feature=w[:768*260].reshape(768,260)
    bias=w[768*260:769*260]
    z=[]
    for r in rows:
        b=chess.Board(r["fen"])
        ids=[(p.piece_type-1+6*(p.color!=b.turn))*64+(s if b.turn else s^56)
             for s,p in b.piece_map().items()]
        flipped=[((v+384)%768)^56 for v in ids]
        z.append(np.r_[feature[ids].sum(0)+bias,feature[flipped].sum(0)+bias])
    return np.clip(z,0,1)


def fit(x,y,alpha):
    mu=x.mean(0)
    a=x-mu
    w=np.linalg.solve(a.T@a+alpha*np.eye(x.shape[1]),a.T@(y-y.mean()))
    return w, y.mean()-mu@w


def metrics(y,p):
    err=p-y
    return dict(mae=float(np.abs(err).mean()),mse=float((err**2).mean()),
                r2=float(1-(err**2).sum()/((y-y.mean())**2).sum()))


def main():
    start=monotonic()
    rows=sample()
    for r in rows[1000:1300]:
        rows.append(dict(split="after",game=r["game"],third=r["third"],ply=r["ply"]+1,fen=r["next_fen"]))
    print("Sampled",len(rows),round(monotonic()-start,1),flush=True)
    with chess.engine.SimpleEngine.popen_uci(str(STOCKFISH),cwd=str(STOCKFISH.parent)) as sf:
        assert sf.id["name"]=="Stockfish 19"
        sf.configure(OPTIONS)
        for i,r in enumerate(rows):
            r.update(label(sf,r["fen"]))
            if i%200==199:
                print(i+1,round(monotonic()-start,1),flush=True)
    x=readings(rows)
    y=np.array([r["sharpness"] for r in rows])
    legal=np.array([[float(r["legal"])] for r in rows])
    tr,va,after=slice(1000),slice(1000,1300),slice(1300,None)
    # Choose a penalty on training games only. One independent position per game.
    fold=np.random.default_rng(SEED).permutation(1000)%5
    cv={}
    for alpha in (.1,1.,10.,100.,1000.,10000.):
        pred=np.zeros(1000)
        for k in range(5):
            keep=fold!=k
            w,b=fit(x[tr][keep],y[tr][keep],alpha)
            pred[~keep]=np.clip(x[tr][~keep]@w+b,0,1)
        cv[alpha]=metrics(y[tr],pred)["mse"]
    penalty=min(cv,key=cv.get)
    w,b=fit(x[tr],y[tr],penalty)
    a,c=fit(legal[tr],y[tr],0)
    preds=dict(mean=np.full_like(y,y[tr].mean()),legal_count=np.clip(legal@a+c,0,1),
               readout=np.clip(x@w+b,0,1))
    results={}
    for key,p in preds.items():
        results[key]=dict(before=metrics(y[va],p[va]),after=metrics(y[after],p[after]),
                          change=metrics(y[after]-y[va],p[after]-p[va]))
    for r,p,q in zip(rows,preds["readout"],preds["legal_count"]):
        r.update(prediction=float(p),legal_count_prediction=float(q))
    choices=[r for r in rows[va] if r["legal"]>=30 and max(map(abs,r["score_cp"]))<1500]
    sharp=max(choices,key=lambda r:(r["sharpness"],r["legal"]))
    quiet=min(choices,key=lambda r:(r["sharpness"],abs(r["legal"]-sharp["legal"])))
    quantiles=[0,.1,.25,.5,.75,.9,1]
    report=dict(seed=SEED,model="models/named/structure-p.nnue",model_sha256=hash_file(MODEL),
                stockfish_sha256=hash_file(STOCKFISH),judge="Stockfish 19",depth=DEPTH,options=OPTIONS,
                sample="One sampled board per game from data/lines.txt. Games 2001–50000 train, 1–2000 validate. "
                       "Balanced by side to move and thirds of plies 10 through five before the last annotation. "
                       "Reject duplicate piece placement plus side and terminal boards. 300 after-boards follow "
                       "one recorded move each, with the opponent now choosing.",
                training_games=1000,validation_games=300,after_positions=300,
                labels="Fresh ucinewgame per board and min(5,legal) distinct legal lines at full depth. "
                       "Mover-relative scores with mate_score 100000. Sharpness is 1 minus the sum of "
                       "max(0,1-gap_cp/100) over alternatives 2 through 5 divided by 4. "
                       "Missing alternatives contribute zero. Within50 includes the best move and is capped at five.",
                method="One affine output clipped to [0,1] on all 520 frozen activations. "
                       "Ridge with unpenalized bias, penalty selected by five-fold training MSE. "
                       "Baselines are the training mean and a clipped linear fit on legal count. "
                       "R² uses the validation mean for each target, including signed after-minus-before change. "
                       "No search decisions use the readout. Shallow analysis and a small sample limit generalization.",
                parameter_count=521,cv_mse=cv,penalty=penalty,training_mean=float(y[tr].mean()),
                validation_mean=float(y[va].mean()),mean_within50=float(np.mean([r["within50"] for r in rows[va]])),
                quantiles=quantiles,actual_quantiles=np.quantile(y[va],quantiles).tolist(),
                predicted_quantiles=np.quantile(preds["readout"][va],quantiles).tolist(),
                results=results,examples=[sharp,quiet],boards=rows)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    np.savez(OUT.with_suffix(".npz"),weight=w,bias=b,legal_weight=a,legal_bias=c,model_sha256=hash_file(MODEL))
    OUT.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf8")
    print(results,sharp,quiet,flush=True)


if __name__=="__main__":
    main()
