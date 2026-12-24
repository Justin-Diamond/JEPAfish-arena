"""Rebuild the matched flagship comparison from PGNs and the original public scores.

Run python bench/fixed_field.py with NumPy installed. The former four-label
opponent remains accessible by archive ID. No variant fit uses the flagship pair.
"""
from collections import Counter
import gzip
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from hashlib import sha256
import json
import random
import re
from tempfile import TemporaryDirectory
import numpy as np
import publish_clocks as pc

ROOT, OUT = pc.ROOT, pc.OUTPUT
FIXED = 'Super Benchmark NNUE'
ARCHIVE = 'Classic Benchmark NNUE'
BOOK = [line.split('|')[0].strip() for line in (ROOT/'bench/final50.txt').read_text().splitlines()
        if line and not line.startswith('#')]
random.Random(701).shuffle(BOOK)


def audit():
    folders = [ROOT/'models'/name for name in ('dozen-million', 'benchmark384-million')]
    left, right = [pc.read(p/'config.json') for p in folders]
    for key in ('seed','epochs','batch','size','initial_sha256','train_hashes','validation_hashes','source_hashes'):
        assert left[key] == right[key], key
    assert right['concept_supervision'] and right['match_jepa_rng'] and right['mode']=='baseline'
    assert sha256((ROOT/'training/benchmark384.py').read_bytes()).hexdigest()==right['trainer_sha256']
    a,b = [pc.read(p/(stem+'.json')) for p,stem in zip(folders,('dozen','benchmark'))]
    for key in ('training_games','training_positions','validation_positions','validation_games',
                'width_per_side','trainable_evaluator_parameters','explicit_per_side'):
        assert a[key]==b[key],key
    assert a['named_terms'].keys()==b['named_terms'].keys() and len(a['named_terms'])==12
    for term,x in a['named_terms'].items():
        for key in ('indices','scale','offset','training_mean'):
            assert x[key]==b['named_terms'][term][key],term
    for folder,stem,model in zip(folders,('dozen','benchmark'),(a,b)):
        assert sha256((folder/(stem+'.nnue')).read_bytes()).hexdigest()==model['sha256']
    assert (folders[1]/'benchmark.nnue').read_bytes()==(ROOT/'public/engine/Benchmark-384.nnue').read_bytes()
    print('Matched evaluator',a['trainable_evaluator_parameters'],list(a['named_terms']))


def unpack(name):
    return json.loads(gzip.decompress((OUT/f'{name}.bin').read_bytes()))


def replacement(test,source,archive):
    i,a,b=test['id'],test['dev'],test['base']
    new=i>=94000
    games=unpack(i) if new else [g for j in range(10) for g in unpack(f'{i}-{j}')]
    assert len(games)==100 and FIXED in (a,b)
    archive.writestr(ZipInfo(f'{i}.pgn'), '\n\n'.join(g['pgn'].strip() for g in games)+'\n',compress_type=ZIP_DEFLATED)
    by_opening={}
    stats=[Counter(),Counter()]
    for n,g in enumerate(games,1):
        pgn=g['pgn']
        h=dict(re.findall(r'^\[(\w+) "(.*)"\]$',pgn,re.M))
        assert int(h['Round'])==n and g['testId']==i and g['gameNumber']==n
        assert h['Opening']==BOOK[(n-1)//2] and h['SearchLimit']==test['tc']
        assert (h['White'],h['Black'])==((a,b) if n%2 else (b,a))
        value={'1-0':2,'1/2-1/2':1,'0-1':0}[h['Result']]
        by_opening.setdefault(h['Opening'],[]).append(value if n%2 else 2-value)
        # Published PGNs give per-move times rounded to milliseconds.
        comments=re.findall(r'\{([^{}]+)\}',pgn)
        start=len(opening_moves[h['Opening']])
        for ply,comment in enumerate(comments,start):
            row=stats[(ply+n-1)%2]
            row['moves']+=1
            for key,pattern in [('nodes',r' n=(\d+)'),('depth',r'/(\d+)'),('ms',r' ([0-9.]+)s')]:
                m=re.search(pattern,comment)
                if m:
                    row[key]+=float(m[1])*(1000 if key=='ms' else 1)
                    row[key+'Count']+=1
        for row in stats:
            row['plies']+=start+len(comments)
        if h['Termination']=='time forfeit':
            stats[int(by_opening[h['Opening']][-1]==2)]['flags']+=1
    scores=''.join(str(v) for title in source['openings'] for v in by_opening[title])
    source['scores'][str(i)]=scores
    w,d,l=[scores.count(z) for z in '210']
    assert [w,d,l]==[test[k] for k in (('wins','draws','losses') if new else 'wdl')]
    def metrics(j):
        s=stats[j]
        avg=lambda k: round(s[k]/s[k+'Count'],3) if s[k+'Count'] else None
        values=dict(moves=s['moves'],nodes=avg('nodes'),depth=avg('depth'),ms=avg('ms'))
        if not new:
            raw=test['baseStats' if j else 'devStats']
            values.update({k:raw[k] for k in values if k in raw})
        ns=round(values['ms']*values['moves']*1e6)
        return dict(**values,wallNS=ns,wall=ns/1e9,plies=s['plies']/100,flags=s['flags'],
                    acpl=None,n=0,judgedGames=0,acplComplete=False)
    return dict(id=i,dev=a,base=b,w=w,d=d,l=l,games=100,scorePct=w+d/2,
                origin='replacement' if new else 'historical',verified=True,tc=test['tc'],
                book='final50.txt',devStats=metrics(0),baseStats=metrics(1),acplComplete=False)


opening_moves={s.split('|')[0].strip():s.split('|')[1].split() for s in
               (ROOT/'bench/final50.txt').read_text().splitlines() if '|' in s}


def publish(speed,summary,draws,source):
    event='speed' if speed else 'long'
    prefix='fixed-speed' if speed else 'fixed'
    field=pc.read(OUT/('rated-speed-field.json' if speed else 'rated-field.json'))
    # Confirm the same opening order, fit and offsets reproduce the previous release.
    with TemporaryDirectory() as tmp:
        from pathlib import Path
        stage=Path(tmp)
        before={r['name']:(r['estimate'],r['openingCI']) for r in field['rows']}
        pc.BENCH=ARCHIVE
        pc.evaluate(event,field,source,draws,data=stage,output=stage)
        assert before=={r['name']:(r['estimate'],r['openingCI']) for r in field['rows']}
        pc.BENCH=FIXED
        pc.LABELS[FIXED]="NNUE Benchmark"
        field['matches']=[m for m in field['matches'] if ARCHIVE not in (m['dev'],m['base'])]
        row=next(r for r in field['rows'] if r['name']==ARCHIVE)
        row.update(name=FIXED,parameters=148033,weightMB=.604452,mb=1.26208,peakMiB=None,
                   notes='Same 12 labeled neurons per side and same score targets as JEPAfish. Supervised training and a fixed ±40 cp window.',
                   source='training/benchmark384.py')
        names={r['name'] for r in field['rows']}
        tests=[t['test'] for t in unpack('fixed-index') if (t['test']['tc']=='MT=20')==speed]
        if speed:
            tests.extend(m for m in pc.read(OUT/'profiles.json')['matches'] if FIXED in (m['dev'],m['base'])
                         and {m['dev'],m['base']}<=names and m['tc']=='MT=20' and m['games']==100)
        assert len(tests)==18,len(tests)
        with ZipFile(pc.DATA/(prefix+'-benchmark.zip'),'w') as archive:
            field['matches'].extend(replacement(t,source,archive) for t in tests)
        assert len(set(m['id'] for m in field['matches']))==171
        field['rows']=pc.speed_pool(field,names)['rows']
        field['acplComplete']=False
        for r in field['rows']:
            r['originalEstimate']=before.get(r['name'],(None,))[0]
            r['acplComplete']=False
            r['flags']=sum(m[k+'Stats'].get('flags',0) for m in field['matches'] for k in ('dev','base') if m[k]==r['name'])
            assert r['games']==1800
        field['counts'].update(judgedGames=sum(r['judgedGames'] for r in field['rows'])//2,
                               sampledDecisions=sum(r['n'] for r in field['rows']),
                               judgedPairings=sum(m.get('acplComplete',False) for m in field['matches']))
        field['flags']=field['counts']['flags']=sum(r['flags'] for r in field['rows'])
        field['replacement']=True
        field['methods']['schedule']=('Flexible 20 ms per move. Seventeen archived fixed-window matches and one new match against Stockfish 19 (2400).' if speed else
            '60 seconds plus 600 ms per move. A 250 ms overrun triggers a flag. The 18 new matches use the supervised 12-label evaluator. Both flagship Windows engines ran under Wine. Stockfish 19 ran natively on Linux.')
        key='ratedSpeed' if speed else 'rated'
        result=pc.evaluate(event,field,source,draws,data=stage,output=stage)
        result['variantRatings']=summary[key]['variantRatings']
        summary[key]=result
        pc.save(OUT/(prefix+'-field.json'),field)
        for suffix in ('field.csv','opponents.csv'):
            (pc.DATA/(prefix+'-'+suffix)).write_bytes((stage/(event+'-'+suffix)).read_bytes())


if __name__=='__main__':
    audit()
    summary=pc.read(ROOT/'arena-summary.json')
    source=pc.read(pc.INPUT)
    sampled=np.random.default_rng(pc.SEED).integers(50,size=(pc.REPS,50))
    weights=np.zeros((pc.REPS+1,50))
    weights[0]=1
    np.add.at(weights,(np.arange(1,pc.REPS+1)[:,None],sampled),1)
    for clock in (False,True):
        publish(clock,summary,weights,source)
    summary['flags']=summary['rated']['flags']
    summary['matchIds']=sorted(set(summary['matchIds']+summary['rated']['matchIds']))
    pc.save(ROOT/'fixed-summary.json',summary)
