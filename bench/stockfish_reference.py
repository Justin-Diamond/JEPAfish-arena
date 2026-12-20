"""Verify the 2,400 UCI setting and export all 26 matches without touching the Elo anchor."""
import argparse
import json
from flagship_ladder import (ROOT, audit, common_hashes, checkpoint, reference, active_draws,
                             interval, points, check_trial)
from pilot_replays import pack, OUT, archive, catalogue


def publish(check=False):
    path = ROOT / 'runs/stockfish2400/flagship.log'
    result = json.loads(path.read_text(encoding="utf8").splitlines()[-1])
    number = result["id"]
    d = json.loads((ROOT / f'runs/match-{number}.json').read_bytes())
    c = d['config']
    assert result == d['results'] and not result['error'] and result['games'] == 100
    assert result['dev'] == 'Super JEPAfish' and result['base'] == 'Stockfish 19 (2400)'
    assert c['base_config'] == dict(Threads=1, Hash=16, UCI_LimitStrength=True, UCI_Elo=2400)
    assert c['dev_mode'] == 'super' and c['jobs'] == 4 and c['movetime']==20 and c['hash']==16
    assert c['base_uci']['name'] == 'Stockfish 19'
    pt = checkpoint('1m')
    assert d['sha256'] == dict(dev=pt['sha256'],dev_pred=pt['predictorSha256'],**common_hashes())
    assert d['openings'] == reference()['openings']
    check_trial(d, sorted(d['openings']))
    audit(number)
    summary = dict(test=number, player="JEPAfish", opponent="Stockfish 19", setting=2400,
                   games=result['games'], wins=result['wins'], draws=result['draws'], losses=result['losses'],
                   winRatePct=result["wins"]*100/result["games"], scorePct=interval(active_draws() @ points(d)),
                   conditions=c['base_config'], budgetMs=20, jobs=c["jobs"], seed=c["seed"], pairs=50,
                   bootstrapSamples=5000, sha256=d['sha256'])
    from stockfish2400_field import completed
    from four_ratings import ACTIVE
    matches = list(completed())
    assert len(matches) == len(ACTIVE)-1 == 26
    items = []
    for trial in matches:
        ident = trial["results"]["id"]
        assert (ROOT / f"runs/four-arena/judge/{ident}.verified").is_file(), ident
        paths = [OUT/f"{ident}-{i}.bin" for i in range(10)]
        item = pack(ident, paths, check)
        item['test']['scope'] = 'tournament'
        assert len(item["games"]) == 100
        items.append(item)
    assert len({item["test"]["id"] for item in items}) == len(items)
    dest = OUT.parent/"study-data"/"stockfish-2400.json"
    if check:
        assert catalogue(OUT/"reference.bin") == items and json.loads(dest.read_bytes()) == summary
    else:
        archive.store("reference", items)
        dest.write_text(json.dumps(summary, indent=2)+"\n", encoding="utf8",newline="\n")
    print("Verified", number, summary['scorePct'])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for match verification.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--check', action="store_true")
    publish(cli.parse_args().check)
