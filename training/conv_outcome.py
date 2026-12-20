"""Alternative scalar readout for the frozen JEPA encoder, with no engine-score labels."""
from pathlib import Path
import json
import hashlib
import numpy as np
import torch
from torch import nn
from conv_pilot import board, OUT


def game_positions():
    # Read only the result token. All input shards begin on ply six.
    result = {"1-0":1., "0-1":-1., "1/2-1/2":0.}
    with open("data/lines.txt",encoding="utf8") as f:
        outcomes = np.array([result[l.rsplit(None,1)[-1]] for l in f])
    assert len(outcomes)==50000
    for s in range(4,100):
        with np.load(f"data/shard{s:03}.npz") as d:
            x,ids=d["x"],d["valid"]
        starts=np.r_[0,ids[1:][np.diff(ids)>1]]
        lengths=np.diff(np.r_[starts,len(x)])
        assert len(starts)==500 and (lengths>=5).all()
        assert len(ids)==len(x)-4*500 and (np.diff(ids)[np.diff(ids)>1]==5).all()
        # Balance games in the fit. Take four spread-out positions per game.
        ix=(starts[:,None]+(lengths[:,None]*np.array([.25,.5,.75,.95])).astype(int))
        black=(ix-starts[:,None])%2
        p=x[ix]
        p=np.where((black==1)[:,:,None] & (p!=768), ((p+384)%768)^56, p)
        y=outcomes[s*500:s*500+500,None]*(1-2*black)
        yield torch.from_numpy(p.reshape(-1,1,32)),torch.from_numpy(y.reshape(-1))


@torch.no_grad()
def main():
    # The folded feature extractor is identical to frozen.jpc, byte for byte.
    raw=(OUT/"frozen.jpc").read_bytes()
    features=raw[:8+4016*4]
    assert features[:8]==b'JPCONV01'
    weights=torch.from_numpy(np.frombuffer(features[8:],dtype="<f4").copy())
    conv=nn.Sequential(nn.Conv2d(12,32,3,padding=1),nn.ReLU(),
                       nn.Conv2d(32,16,1),nn.ReLU()).eval()
    i=0
    for param in conv.parameters():
        param.copy_(weights[i:i+param.numel()].view_as(param))
        i+=param.numel()
    assert i==4016
    conv.to(memory_format=torch.channels_last)
    gram=torch.zeros((1025,1025),dtype=torch.float64)
    rhs=torch.zeros(1025,dtype=torch.float64)
    for x,y in game_positions():
        z=conv(board(x)).flatten(1)
        z=torch.cat([z,torch.ones(len(x),1)],dim=1)
        gram+=(z.T@z).double()
        rhs+=z.double().T@y
    # Linear least squares with weak ridge on features and unpenalized intercept.
    reg=torch.eye(1025,dtype=torch.float64)*10.
    reg[-1,-1]=0.
    assert int(gram[-1,-1])==192000
    w=torch.linalg.solve(gram+reg,rhs)
    # Scale only sets search units. A predicted 75% game score maps to +2 pawns.
    # It is not a calibrated conversion to Stockfish centipawns.
    out=features+(4*w).numpy().astype('<f4').tobytes()
    (OUT/'outcome.jpc').write_bytes(out)
    meta=dict(positions=192000, games=48000, weights_sha256=hashlib.sha256(out).hexdigest(),
              encoder_sha256=hashlib.sha256(features).hexdigest(), target="game score (+1/0/-1)",
              scale=4, ridge=10)
    (OUT/"outcome.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")
    print(meta)


if __name__=="__main__":
    main()
