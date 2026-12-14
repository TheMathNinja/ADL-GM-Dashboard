"""A public build marker lets the email reporter verify the deployed Pages build."""
import csv
import json
import os
from pathlib import Path

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    marker = dict(run_id=os.environ['GITHUB_RUN_ID'],
                  season=int(os.environ['CURRENT_SEASON']),
                  week=int(os.environ.get('READY_WEEK') or 0),
                  process=os.environ.get('REFRESH_PROCESS', 'manual'))
    if not marker['week']:
        # Manual rebuilds can refresh an already official week without a poll.
        with (root / 'data/score_metadata.csv').open() as source:
            row = next(csv.DictReader(source))
        if int(row['season']) != marker['season'] or not 1 <= int(row['week']) <= 17:
            raise ValueError('No validated ADL week for publication')
        marker['week'] = int(row['week'])
        if int(row['official_week']) >= marker['week']:
            marker['process'] = 'official'
    (root / 'docs/weekly-refresh-status.json').write_text(json.dumps(marker, indent=2) + '\n')
