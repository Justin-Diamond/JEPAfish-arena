"""Audit 500 paired openings and stratify the bootstrap by execution platform."""
import hashlib
import json
import ltc_retry_stats as stats
import ltc_retry_cloud as cloud

def pool(local, remote):
    if len({p["opening"] for p in local + remote}) != len(local)+len(remote):
        raise ValueError("Repeated opening")
    return stats.summarize([local, remote])

def main():
    cfg, hashes, openings = stats.protocol()
    out = stats.ROOT / 'runs/arena-ltc-retry-cloud'
    def read(folder, leg, starts):
        return [stats.observation(stats.speed.read(folder/'incoming'/f'{leg}-{i}.json'), i, start, cfg, hashes, leg)
                for i,start in enumerate(starts)]
    local = read(stats.OUT, 351, openings)
    a=cloud.settings()
    cfg.update(games=900,jobs=8,book=a.book.name)
    hashes['book']=stats.digest(a.book)
    starts=stats.run.schedule(a)
    assert len(starts)==450 and len({tuple(b.fen().split()[:4]) for _,b in starts+openings})==500
    more,remote=[],[]
    for i,start in enumerate(starts):
        name=f'352-{i}.json'
        receipt=stats.speed.read(out/'receipts'/name)
        raw=(out/'incoming'/name).read_bytes()
        assert receipt['index']==i%10 and receipt['sha256']==hashlib.sha256(raw).hexdigest()
        on_pc=receipt['source']=='local'
        assert on_pc or receipt['source']=='/srv/ltc/retry-results/'+name
        pair=stats.observation(json.loads(raw),i,start,{**cfg,'jobs':5 if on_pc else 8},hashes,352)
        (more if on_pc else remote).append(pair)
    pc=local+more
    result=pool(pc,remote) if remote else stats.summarize([pc])
    assert result['games']==1000
    result.update(local100=stats.summarize([local]),localAll=stats.summarize([pc]),
                  digitalOcean=stats.summarize([remote]) if remote else None)
    stats.write(out/'stats.json',(json.dumps(result,indent=2,allow_nan=False)+'\n').encode(),False)
    print(result['games'],result['retryReductionPct'],result['scorePct95'])

if __name__=='__main__':
    main()
