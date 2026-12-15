"""Append a verified previous season before new weekly data replaces it."""
import csv
import io
import json
import math
from decimal import Decimal


def archive(data, league, year):
    adl = league == 'ADL'
    lid = {'ADL': '60206', 'FAFL': '22686'}[league]
    target = data / ('bonus_history.csv' if adl else 'historical_weekly.csv')
    source = data / ('weekly_team_metrics.csv' if adl else 'current_weekly.csv')
    raw = target.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    if any(int(row['season']) == year for row in reader):
        return False  # The input validator checks full coverage. Never overwrite history.
    receipt = json.loads((data/'refresh_receipts/corrections.json').read_bytes())
    required = dict(season=year, league_id=lid, week=17, status='success',
                    process='corrections', bonus_mfl_verified=True, payouts_verified=True)
    if any(receipt.get(k) != v for k, v in required.items()):
        raise ValueError(f'No verified {league} Week 17 correction receipt for {year}')
    if adl:
        with (data/'score_metadata.csv').open() as f:
            meta, = csv.DictReader(f)
        if (int(meta['season']), int(meta['week']), int(meta['official_week'])) != (year,17,17):
            raise ValueError('ADL scores are not final')
    else:
        ctx = json.loads((data/'weekly_source_context.json').read_bytes())
        if ctx['week'] != 17 or ctx['status'] != 'official':
            raise ValueError('FAFL scores are not final')
        divisions = {team['id']:team['division'] for team in ctx['meta']}
    with source.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    teams = [f'{i:04}' for i in range(1,33)]
    table = {(int(r['week']), r['franchise_id']):r for r in rows}
    expected = {(w,t) for w in range(1,18) for t in teams}
    if set(table) != expected or len(rows) != len(expected) or any(int(r['season']) != year for r in rows):
        raise ValueError('Wrong season, missing or duplicate franchise weeks')
    fields = ['franchise_score','potential_points'] if adl else ['points','potential','off','deff']
    if any(not math.isfinite(float(r[k])) for r in rows for k in fields):
        raise ValueError('Nonfinite weekly score')
    buf = io.StringIO()
    writer = csv.DictWriter(buf, reader.fieldnames, lineterminator='\n')
    for week in range(1,13 if adl else 18):
        points = {t:Decimal(table[week,t][fields[0]]) for t in teams}
        for team in teams:
            row = table[week,team]
            out = dict(season=year,week=week,franchise_id=team)
            if adl:
                out.update(points_for_week=row['franchise_score'],potential_points_week=row['potential_points'])
            else:
                div = divisions[team]
                credits = sum(1 if points[team]>p else .5 if points[team]==p else 0
                              for other,p in points.items() if other!=team)
                out.update(points=row['points'],potential=row['potential'],off=row['off'],
                           division=div,conference=ctx['divmap'][div],allplay=credits/31)
                out['def'] = row['deff']
            writer.writerow(out)
    tmp = target.with_suffix('.csv.tmp')
    tmp.write_bytes(raw + (b'' if raw.endswith(b'\n') else b'\n') + buf.getvalue().encode())
    tmp.replace(target)
    return True
