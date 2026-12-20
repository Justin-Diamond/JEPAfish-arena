"""Decode the four contributions to a static score. Pass a quoted FEN on the command line."""
from pathlib import Path
import argparse
import json
import hashlib
import sys
import chess
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
DIR=ROOT/"models/conv-pilot"
sys.path.insert(0,str(ROOT/"training"))
from prepare import encode


def representation(board, blob):
    raw=np.frombuffer(blob,dtype="<f4",offset=8).astype(np.float64)
    assert blob[:8]==b'JPCONV01' and raw.size==5041
    w1,b1,w2,b2,w,b=np.split(raw,[3456,3488,4000,4016,5040])
    x=np.zeros((12,10,10))
    for s,piece in board.piece_map().items():
        r,c=divmod(s if board.turn else s^56,8)
        x[piece.piece_type-1+6*(piece.color!=board.turn),r+1,c+1]=1
    patches=np.lib.stride_tricks.sliding_window_view(x,(3,3),axis=(1,2))
    z=np.maximum(0,np.einsum('crsij,ocij->ors',patches,w1.reshape(32,12,3,3))+b1[:,None,None])
    z=np.maximum(0,w2.reshape(16,32)@z.reshape(32,64)+b2[:,None])
    return z,float(z.ravel()@w+b[0])


def explain(board):
    meta=json.loads((DIR/'concepts.json').read_bytes())
    maps=DIR/'concept-heads.npz'
    assert hashlib.sha256(maps.read_bytes()).hexdigest()==meta['heads_sha256']
    scales=np.array([40,100,100,100])
    true=np.array(encode(board)[1]).reshape(4,2)
    sign=1 if board.turn else -1
    report=dict(fen=board.fen(),perspective="White",horizon=4,units="White and Black. Material in pawns. Other concepts in points. Contributions in cp.")
    with np.load(maps) as d:
        for model,key,bias in [('concept','now','bias'),('future','future','future_bias')]:
            blob=(DIR/(model+'.jpc')).read_bytes()
            assert hashlib.sha256(blob).hexdigest()==meta[model+'_sha256']
            z,score=representation(board,blob)
            v=(d[key].reshape(8,-1)@z.ravel()+d[bias]).reshape(4,2)
            if not board.turn:
                v=v[:,::-1]
            terms=(v[:,0]-v[:,1])*d['coefficients']*100
            assert abs(terms.sum()-100*sign*score)<.01
            report[key]=dict(total_cp=round(terms.sum(),3))
            for j,name in enumerate(meta['labels']):
                item=dict(predicted=(v[j]*scales[j]).round(3).tolist(),contribution_cp=round(terms[j],3))
                if key=='now':
                    item['deterministic']=(true[j]*scales[j]).round(3).tolist()
                report[key][name]=item
    return report


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('fen',nargs='?',default=chess.STARTING_FEN)
    print(json.dumps(explain(chess.Board(args.parse_args().fen)),indent=2))
