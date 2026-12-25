"""Recompute the compact evaluation tables and confirm the selection of every grid winner."""
from pathlib import Path
from zipfile import ZipFile
from statistics import mean, stdev
import csv
from math import sqrt, isclose

data = ZipFile(Path(__file__).resolve().parents[1]/'public/minnow/study-data.zip')
def read(name):
    return list(csv.DictReader(data.read(f'fine/{name}.csv').decode().splitlines()))

def check(a,b,tolerance=1e-5):
    assert isclose(float(a),float(b),abs_tol=tolerance),(a,b)

def audit():
    values={}
    for row in read('grid'):
        size=int(row['parameters'])
        assert size==771*int(row['width_per_side'])+1
        policy='Labeled' if int(row['labeled']) else 'Latent'
        key=(size,int(row['games']))
        scores=values.setdefault(key,{})
        assert policy+' JEPA' not in scores
        a,b=float(row['JEPA_MAE_cp']),float(row['supervised_MAE_cp'])
        scores.update({policy+' JEPA':a,policy+' NNUE':b})
        check(b-a,row['supervised_minus_JEPA'],2e-5)
    assert len(values)==96
    for row in read('best'):
        key=(int(row['Parameters']),int(row['Training games']))
        scores=values.pop(key)
        assert len(scores)==4
        for name,score in scores.items():check(row[name],score,2e-5)
        first,second,*_=sorted(scores,key=scores.get)
        assert (first,second)==(row['Lowest error'],row['Runner-up']),key
        check(scores[first],row['MAE cp'])
        check(scores[second]-scores[first],row['Lead cp'],2e-5)
    assert not values
    seeds=read('seeds')
    assert len(seeds)==240
    for row in read('robustness'):
        gains=[]
        for labels,name in [(0,'Latent'),(12,'Labeled')]:
            matches=sorted([m for m in seeds if m['games']==row['games'] and int(m['labels'])==labels],key=lambda m:int(m['seed']))
            assert [int(m['seed']) for m in matches]==list(range(42,52))
            for arch in ('JEPA','NNUE'):
                check(mean(float(m[arch+'_cp']) for m in matches),row[name+' '+arch])
            gains.append([float(m['NNUE_cp'])-float(m['JEPA_cp']) for m in matches])
        gains.append([a-b for a,b in zip(*gains)])
        for label,x in zip(('latent JEPA gain','labeled JEPA gain','latent gain minus labeled gain'),gains):
            delta=2.262157*stdev(x)/sqrt(10)
            for suffix,value in [('mean',mean(x)),('low95',mean(x)-delta),('high95',mean(x)+delta),('positive_seeds',sum(v>0 for v in x))]:
                check(value,row[label+' '+suffix])
    print('Verified 384 grid evaluations, 96 winners and 240 paired training comparisons.')
if __name__=='__main__':
    audit()
