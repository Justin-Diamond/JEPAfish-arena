"""Isolate evaluator width, gradient routing and search preprocessing in paired local matches."""
import argparse
import sys
import time
import json
import subprocess

from named_matches import OUT, ROOT
from structure_matches import audit

SMALL='models/named/structure-nq.nnue'
SINGLE='models/presearch/shared520.nnue'
TRIPLE='models/presearch/three520.nnue'
CASES={
    'width':('structure712','712 joint'),
    'nodes':('structure712','712 joint'),
    'predictive':('predictive712','712 predictive'),
    'off':('tuned','520 off'),
    'fixed':('order6','Shared fixed 6'),
    'three':('ordering','Three adaptive'),
    'correction':('foresight','Shared score adjustment')
}


def options(case):
    key,label=CASES[case]
    if case in ('width','nodes','predictive'):
        return ['--engine','engine/jepa-712.exe','--dev-model',f'models/named/{key}.nnue',
                '--dev-mode','tuned','--dev-label',label,'--base-engine','engine/jepa-520.exe',
                '--base-option','Model=../models/named/structure-nq.nnue','--base-option','Mode=tuned',
                '--base-label','520 joint']
    assert (ROOT/SMALL).read_bytes()==(ROOT/SINGLE).read_bytes()==(ROOT/TRIPLE).read_bytes()
    return ['--engine','engine/jepa-presearch.exe','--dev-model',SINGLE,
            '--dev-mode','ordering','--dev-label','Shared adaptive ordering',
            '--base-model',TRIPLE if case=='three' else SINGLE,'--base-mode',key,'--base-label',label]


def play(case):
    path=OUT/f'presearch-{case}.log'
    if path.exists(): raise FileExistsError(path)
    tc=['--nodes','16000'] if case=='nodes' else ['--movetime','26']
    args=[*options(case),'--book','bench/target400.txt','--games','200','--seed','6512','--jobs','12',
          '--hash','16','--no-adjudication','--max-plies','300','--no-feed',*tc]
    with path.open('w',encoding='utf8') as log:
        status=subprocess.call([sys.executable,'-B','-u','bench/run.py',*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    rows=path.read_text(encoding='utf8').splitlines()
    print('\n'.join(rows[-16 if status else -1:]),flush=True)
    if status: raise SystemExit(status)
    data=json.loads(rows[-1])
    assert data['games']==200 and not data['error']
    return data['id']


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('cases',nargs='+',choices=CASES)
    args=p.parse_args()
    ids=[]
    for case in args.cases:
        if case in ('width','nodes','predictive'):
            path=ROOT/'models/named'/(CASES[case][0]+'.json')
            for _ in range(240):
                if path.exists(): break
                time.sleep(1)
            assert path.exists()
        ids.append(play(case))
    for i in ids: audit(i)
