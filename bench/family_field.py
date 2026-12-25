"""Recalculate the main full-bounds pair from completed, archived games."""
import publish_clocks as pc
from pathlib import Path
from tempfile import TemporaryDirectory
from minnow_results import draws

def add_policy_variants(field, result, previous):
    # Keep the original CCI-aligned estimates. Do not refit the rated field.
    names = {'Searchless JEPAfish', 'Oracle JEPAfish'}
    external = {r['name'] for r in field['rows'] if r['group'] in ('External','Policy')}
    assert len(external)==17
    rows = [dict(r, archivedPolicy=True, rank=None) for r in previous['variants'] if r['name'] in names]
    matches = [m for m in previous['variantMatches'] if names.intersection((m['dev'], m['base']))]
    assert len(rows)==2 and len(matches)==34
    for r in rows:
        legs = [m for m in matches if r['name'] in (m['dev'],m['base'])]
        assert {m['base'] if m['dev']==r['name'] else m['dev'] for m in legs} == external
        assert all(m['tc']=='60+0.6' and m['games']==100 for m in legs)
        result['variantRatings'][r['name']]=r['elo']
    field.update(variants=rows, variantMatches=matches)

def publish():
    src=pc.read(pc.INPUT)
    summary=pc.read(pc.ROOT/'fixed-summary.json')
    pc.FISH='JEPAfish 384 (1M)'
    pc.BENCH='Benchmark NNUE 384 (1M)'
    pc.LABELS.update({pc.FISH:'JEPAfish',pc.BENCH:'NNUE Benchmark'})
    for speed in [False,True]:
        mode='speed' if speed else 'long'
        prefix='family-speed' if speed else 'family'
        raw=pc.read(pc.OUTPUT/('field.json' if speed else 'long-field.json'))
        previous=pc.read(pc.OUTPUT/('rated-speed-field.json' if speed else 'rated-field.json'))
        original={r['name']:r['estimate'] for r in previous['rows']}
        active=(set(original)-{'Classic Benchmark NNUE','Super JEPAfish'})|{pc.FISH,pc.BENCH}
        field=pc.speed_pool(raw,active)
        assert len(active)==19 and len(field['matches'])==171
        for r in field['rows']:
            assert r['games']==1800
            r['originalEstimate']=original.get(r['name'])
            if r['name'] in (pc.FISH,pc.BENCH):
                assert r['parameters']==148033
                r['engineBytes']=1262080
                r['mb']=1.26208
                r.update(notes='12 labeled neurons per side. Full search bounds, no live predictor.')
        field['flags']=field['counts']['flags']=sum(r.get('flags',0) for r in field['rows'])
        field.update(replacement=True,variants=[],variantMatches=[],family=True)
        field['methods']['schedule']='20 ms per move' if speed else '60 seconds plus 600 ms per move. Fifty openings, both colors.'
        with TemporaryDirectory() as d:
            stage=Path(d)
            result=pc.evaluate(mode,field,src,draws(),data=stage,output=stage)
            for suffix in ['field.csv','opponents.csv']:
                (pc.DATA/(prefix+'-'+suffix)).write_bytes((stage/(mode+'-'+suffix)).read_bytes())
        for table in ('poolGaps','directMatches'):
            field[table]['jepaVsNnue']=field[table].pop('superVsRegularBenchmark')
        result['variantRatings']={}
        if not speed:
            add_policy_variants(field, result, previous)
            for family in ('minnow','guppy'):
                path=pc.ROOT/f'public/{family}/results.json'
                if not path.exists(): continue
                study=pc.read(path)
                assert study['games']==3500 and len(study['players'])==2
                for j,p in enumerate(study['players']):
                    assert p['w']+p['d']+p['l']==1800
                    name=f'NNUE {family.title()} Benchmark' if j else 'JEPA'+family
                    result['variantRatings'][name]=round(p['elo'][0])
        summary['ratedSpeed' if speed else 'rated']=result
        pc.save(pc.OUTPUT/(prefix+'-field.json'),field)
    pc.save(pc.ROOT/'family-summary.json',summary)
if __name__=='__main__':publish()
