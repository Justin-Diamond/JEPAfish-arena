"""Five pre-selected paired OpenBench comparisons. Run after structure_sweep.py."""
import argparse
import json
import sys
import time
import subprocess
from pathlib import Path

from named_matches import CASES, OUT, ROOT, run

PLAYERS={
    'orig':('named10','520 ten concepts'),
    'p':('structure-p','520 merged pawns'),
    'nq':('structure-nq','520 pawns + knight + queen'),
    'n':('structure-n','520 pawns + knight'),
    'q':('structure-q','520 pawns + queen'),
}
SERIES={'merge':('p','orig'),'combined':('nq','p'),'replace':('nq','orig'),
        'knight':('n','p'),'queen':('q','p')}


def match(test):
    tag='structure-'+test
    path=OUT/(tag+'.log')
    if path.exists(): raise FileExistsError(path)
    args=['--engine','engine/jepa-520.exe']
    for role,side in zip(('dev','base'),SERIES[test]):
        stem,label=PLAYERS[side]
        dest=ROOT/'models'/'named'/(stem+'.nnue')
        for i in range(240):
            if dest.with_suffix('.json').exists(): break
            time.sleep(1)
        assert dest.exists() and dest.with_suffix('.json').exists()
        args.extend(['--'+role+'-model',dest.relative_to(ROOT).as_posix(),'--'+role+'-mode','tuned','--'+role+'-label',label])
    CASES[tag]=args
    run(tag,12)
    result=json.loads(path.read_text(encoding='utf8').splitlines()[-1])
    assert result['games']==200 and not result['error']
    return result['id']


def audit(i):
    for _ in range(4):
        with (OUT/f'audit-{i}.txt').open('w',encoding='utf8') as file:
            p=subprocess.run([sys.executable,'-B','bench/audit.py',str(i)],cwd=ROOT,stdout=file,stderr=subprocess.STDOUT)
        if not p.returncode: return
        time.sleep(3)
    raise RuntimeError(f'Could not audit {i}')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('names',choices=SERIES,nargs='+')
    args=parser.parse_args()
    ids=[]
    for name in args.names: ids.append(match(name))
    for i in ids: audit(i)
