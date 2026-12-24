"""Evaluate exported 12-label NNUEs by held-out game. Run next to data/."""

from pathlib import Path
import argparse
import json
import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def compare(models):
    # Shuffle complete games jointly across models. This conditions on fitted
    # weights and does not measure training-seed or checkpoint-selection effects.
    lengths=[]
    errors={label:[] for label in models}
    for shard in range(4):
        with np.load(f'data/shard{shard:03}.npz') as f:
            ids=f['valid']
            x=f['x'][ids]
            y=f['y'][ids]
        relative=np.where(y[:,9],-y[:,0],y[:,0]).clip(-14,14)
        ends=np.r_[0,np.nonzero(np.diff(ids)>1)[0]+1,len(ids)]
        assert len(ends)==501
        lengths.extend(np.diff(ends))
        for label,(file,width) in models.items():
            a=np.fromfile(file,'<f4')
            assert len(a)==787*width+9
            table=np.vstack([a[:768*width].reshape(768,width),np.zeros((1,width),'f')])
            bias=a[768*width:769*width]
            head=a[769*width:771*width]
            estimates=[]
            for ix in np.array_split(np.arange(len(x)),32):
                row=x[ix]
                other=np.where(row==768,768,((row+384)%768)^56)
                both=np.stack((row,other),1)
                black=y[ix,9]==1
                both[black]=both[black,::-1]
                values=(table[both].sum(2)+bias).clip(0,1)
                scores=values.reshape(-1,2*width)@head+a[-9]
                if file.with_suffix('.curve').exists():
                    curve=np.fromfile(file.with_suffix('.curve'),'<f4')
                    scores+=(values[:,0]**2-values[:,1]**2)@curve
                estimates.extend(scores)
            abs_cp=100*np.abs(np.asarray(estimates,dtype=float)-relative)
            errors[label].extend(np.add.reduceat(abs_cp,ends[:-1]))
    lengths=np.asarray(lengths)
    assert lengths.sum()==106199
    rng=np.random.default_rng(701)
    picks=rng.integers(len(lengths),size=(5000,len(lengths)),dtype=np.int32)
    denom=lengths[picks].sum(axis=1)
    samples={k:np.r_[sum(v)/lengths.sum(),np.asarray(v)[picks].sum(axis=1)/denom] for k,v in errors.items()}

    def interval(v):
        return np.r_[v[0],np.quantile(v[1:],[.025,.975])].round(4).tolist()

    return dict(games=len(lengths),positions=int(lengths.sum()),mae_cp={k:interval(v) for k,v in samples.items()},
                nnue_minus_jepa_cp={k:interval(v-samples['JEPAfish']) for k,v in samples.items() if k!='JEPAfish'})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--published',action='store_true')
    args=parser.parse_args()
    if args.published:
        models={'JEPAfish':(ROOT/'models/dozen-million/dozen.nnue',192),
                'Matched NNUE':(ROOT/'models/benchmark384-million/benchmark.nnue',192)}
    else:
        path=Path('runs/budget-48k')
        models={key:(path/name/'eval.nnue',width) for key,name,width in
                [('JEPAfish','jepa',192),('Matched NNUE','nnue192',192),('Wide NNUE','nnue256',256),('Equal NNUE','equal',256)]}
    results=compare(models)
    for key,(file,width) in models.items():
        meta=file.with_suffix('.json') if args.published else file.parent/'results.json'
        reference=json.loads(meta.read_bytes())['metrics']['mae_pawns']
        assert abs(100*reference-results['mae_cp'][key][0])<.001
    print(json.dumps(results,indent=2))
