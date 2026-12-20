"""Calibrate a zero-weight forecast selector on earlier games and check it on separate validation positions."""
import io
import json
import re
import numpy as np
import torch
import chess.pgn
from single import ROOT, OUT, DEVICE, load_base, BATCH, digest, dataset, matched
from prepare import encode

DEST=ROOT/"runs/single/drift.json"


def anchors():
    path=ROOT/"runs/horizon/games.pgn"
    positions=[]
    for block in re.split(r'(?m)(?=^\[Event ")',path.read_text(encoding="utf8")):
        if not block.startswith(('[Event "OpenBench 448"]','[Event "OpenBench 459"]')): continue
        if int(re.search(r'\[Round "(\d+)"\]',block)[1])%4!=1: continue
        game=chess.pgn.read_game(io.StringIO(block))
        b=game.board()
        for node in game.mainline():
            if getattr(node,"comments",None) or getattr(node,"comment",None):
                x=np.array(encode(b)[0])
                other=np.where(x==768,768,((x+384)%768)^56)
                positions.append([x,other] if b.turn else [other,x])
            b.push(node.move)
    assert len(positions)==13353
    return torch.as_tensor(np.array(positions),device=DEVICE)


@torch.no_grad()
def main():
    torch.set_float32_matmul_precision("highest")
    m=load_base()
    pred=OUT/"named712.nnue.pred"
    raw=torch.from_numpy(np.fromfile(pred,dtype="<f4"))
    i=0
    for p in m.predictor.parameters():
        p.copy_(raw[i:i+p.numel()].view_as(p))
        i+=p.numel()
    assert i==len(raw)==91912
    def displacement(z):
        return (m.forecast(z)-z).double().square().mean(1)
    sample=anchors()
    d=torch.cat([displacement(m.encoder(b)) for b in sample.split(BATCH)]).cpu().numpy()
    low,high=map(float,np.quantile(d,[.35,.90]))
    print("thresholds",low,high,flush=True)
    x,y,ids=matched(dataset(0,4))
    blocks=[]
    for i in ids.split(BATCH):
        z=m.encoder(x[i])
        pred6=m.forecast(z)
        d6=displacement(z)
        truth=m.encoder(x[i+6])
        err=(truth-pred6).double().square().mean(1)
        movement=(truth-z).double().square().mean(1)
        cp=(m.head(pred6)[:,0]-y[i+6,0]).abs()*100
        blocks.append(torch.stack([d6,err,movement,cp],1))
    vals=torch.cat(blocks).cpu().numpy()
    groups={}
    for h,mask in [(8,vals[:,0]<=low),(6,(vals[:,0]>low)&(vals[:,0]<high)),(4,vals[:,0]>=high)]:
        v=vals[mask].mean(axis=0).tolist()
        groups[h]=dict(n=int(mask.sum()),displacement=v[0],latent_error=v[1],actual_change=v[2],value_error_cp=v[3])
    result=dict(calibration="448 and 459, rounds 1, 5, ..., 197 with search comments",calibration_positions=len(d),
                threshold_low=low,threshold_high=high,calibration_mean=float(np.where(d<=low,8,np.where(d>=high,4,6)).mean()),
                source_sha256=digest(pred),validation=len(vals),groups=groups,
                forecast_mse_correlation=float(np.corrcoef(vals[:,0],vals[:,1])[0,1]))
    DEST.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result,flush=True)


if __name__=="__main__":
    main()
