"""Independent second stage. One pair per opening, assigned by index modulo ten."""
import sys
from pathlib import Path
from contextlib import ExitStack
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import ltc_retry_match as local
from ltc_cloud_play import start_players, play_pair

def settings():
    a=local.settings()
    a.book=local.arena.ROOT/'bench/retry450.txt'
    a.games,a.jobs=900,8
    return a

def pair(i):
    dest=Path("retry-results")/f"352-{i}.json"
    if dest.exists():return
    a=settings()
    with ExitStack() as stack:
        engines,hashes=start_players(a,stack)
        assert hashes['dev']==hashes['base']
        play_pair(a,engines,hashes,352,i,openings[i],dest)
        print('saved',i,flush=True)

def setup():
    global openings
    openings=local.arena.run.schedule(settings())
    assert len(openings)==450

if __name__=='__main__':
    slot=int(sys.argv[1])
    assert 0<=slot<10
    setup()
    local.arena.verify_core()
    if '--check' in sys.argv:
        a=settings()
        with ExitStack() as stack:
            engines,hashes=start_players(a,stack)
            assert hashes['dev']==hashes['base']
        print('probe ok',slot,len(openings[slot::10]))
    else:
        assert len(list(Path("results").glob("*.json")))==1365
        Path("retry-results").mkdir(exist_ok=True)
        import fcntl
        claims=Path('local-claims')
        with (claims/'queue.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            (claims/'frozen').touch()
            queue=[i for i in range(slot,450,10) if not (claims/str(i)).exists()]
        print('Cloud pairs',queue,flush=True)
        if queue:
            with ProcessPoolExecutor(8,mp_context=multiprocessing.get_context('spawn'),initializer=setup) as p:
                list(p.map(pair,queue))
        assert len(list(Path('retry-results').glob('*.json')))==len(queue)
