"""Import the immutable commissioner snapshot once, without using live offseason salaries."""
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

path = Path('data/salary_snapshots/end26.json')
et = ZoneInfo('America/New_York')
due = datetime(2027, 1, 7, 12, tzinfo=et)
if not path.exists() and datetime.now(et) >= due:
    try:
        raw = subprocess.check_output(['gh','api','repos/TheMathNinja/ADL-Commissioner-Dashboard/contents/'
                                      +str(path)+'?ref=main','-H','Accept: application/vnd.github.raw+json'])
    except subprocess.CalledProcessError:
        if os.environ.get('REFRESH_REASON')=='End26' or datetime.now(et).month != 1:
            raise
        print('::warning::End26 Sal unavailable. Keeping current season projections provisional.')
        raise SystemExit(0)
    data = json.loads(raw)
    if (data['season'] != 2026 or data['source'] != 'End26 Sal' or data['sheet_id'] != 2026010701
            or not due <= datetime.fromisoformat(data['published_at']) < datetime(2027,1,11,tzinfo=et)):
        raise ValueError('Unexpected End26 Sal publication')
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('xb') as out:
        out.write(raw)
    print('Staged certified End26 Sal for the roster refresh')
