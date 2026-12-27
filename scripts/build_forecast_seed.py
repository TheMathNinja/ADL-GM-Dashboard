"""Package a verified same-week Watch publication with completed YTD inputs."""
import gzip,json,math,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
docs=root/'docs/bonus-games/matchups'
manifest=json.loads((docs/'index.json').read_text())
receipt=json.loads((root/'data/refresh_receipts/corrections.json').read_text())
seed=json.loads(Path(sys.argv[1]).read_text())
week=manifest['currentWeek']
assert (seed['season'],seed['week'],seed['league'])==(manifest['season'],week,manifest['league'])
assert seed['officialCorrectionAt']==receipt['completed_at'] and seed['officialCorrectionWeek']==week-1
assert len(seed['teams'])==32 and all(math.isfinite(t['projectedScore']) for t in seed['teams'])
history={}
for i in range(64):
    part=json.loads((docs/'player-history'/f'{i}.json').read_text())
    assert (part['league'],part['season'],part['through'])==(seed['league'],seed['season'],week-1)
    for pid,rows in part['players'].items():
        scores=[x[0] for x in rows[:week-1] if x and x[0] is not None]
        if scores:history[pid]=sum(scores)/len(scores)
for t in seed['teams']:
    for p in t['starters']+t['bench']:
        if p['projectionSource']=='YTD PPG':
            assert abs(history[p['id']]-p['pregameProjection'])<.001
for key in ['bonusSnapshot','liveSeedWatch','liveSeedWatchBasis']:seed.pop(key,None)
seed.update(historyVersion=manifest['generatedAt'],priorYtd=history)
(root/'data/forecast-seed.json.gz').write_bytes(gzip.compress(json.dumps(seed,separators=(',',':')).encode(),mtime=0))
