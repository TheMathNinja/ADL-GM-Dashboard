"""Check the full published set of EXT hover links offline."""
import base64
import json
from pathlib import Path
import re
import zlib

board = json.loads((Path(__file__).resolve().parents[1] / 'docs/team-tools/board.json').read_text())
bank = json.loads(zlib.decompress(base64.b64decode(board['extDisplay'])))
assert len(bank['views']) == len(board['quotes']) > 0
salary = {pos: set(re.findall(r'data-salary-pr="([^"]+)"', table['html']))
          for pos, table in bank['salary'].items()}
counts = {'avg': 0, 'total': 0, 'salary': 0}
for quote, view in zip(board['quotes'], bank['views']):
    for button in re.findall(r'<button [^>]*rank-popover-trigger[^>]*>',
                             view['identity'] + view['badge'] + view['summary']):
        data = dict(re.findall(r'data-([a-z-]+)="([^"]*)"', button))
        if 'salary-position' in data:
            assert data['salary-pr'] in salary[data['salary-position']], data
            counts['salary'] += 1
        else:
            assert data['points-player'] == quote['id'], data
            key = ' '.join(data['points-' + k] for k in ('year', 'position', 'metric'))
            assert bank['points'][key], key
            counts[data['points-metric']] += 1
assert all(counts.values())
print(counts)
