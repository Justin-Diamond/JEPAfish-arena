"""Build direct-match PGN downloads from the verified OpenBench records."""
import json,gzip,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'public'
for prefix,match in [('family',1135),('family-speed',544)]:
    games=[]
    for i in range(10):
        games.extend(json.load(gzip.open(root/f'arena384/{match}-{i}.bin')))
    assert [g['gameNumber'] for g in games]==list(range(1,101))
    assert all(g['testId']==match for g in games)
    with zipfile.ZipFile(root/f'study-data/{prefix}-benchmark.zip','w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'OpenBench-{match}.pgn',''.join(g['pgn'].strip()+'\n\n' for g in games))
