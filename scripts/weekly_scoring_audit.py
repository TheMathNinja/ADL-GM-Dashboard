"""Advisory only. Compare a verified player-score snapshot with MFL event data."""
if __package__:
    from .mfl_budget import guarded_open
else:
    from mfl_budget import guarded_open
import json
import math
from pathlib import Path
from performance_scoring import array, scoring_details


def compare(official, calculated):
    official, calculated = float(official), float(calculated)
    if not all(map(math.isfinite, (official, calculated))):
        raise ValueError('Invalid score')
    return dict(official=official, calculated=calculated, difference=round(calculated-official, 6))


def audit(scores, players, events, rules, labels):
    lines = {}
    for line in events.split('\n'):
        line = line.replace('\r', '')
        pid = line.partition('|')[0]
        if pid.isdigit():
            lines[pid] = None if pid in lines else line
    positions = {p for group in rules['positionRules'] for p in group['positions'].split('|')}
    differences = []
    checked = 0
    for pid, score in scores.items():
        meta = players.get(pid, {})
        pos = meta.get('position')
        pos = {'K':'PK', 'P':'PN'}.get(pos, pos)
        if pos not in positions or not lines.get(pid):
            continue
        try:
            try:
                result = scoring_details(lines[pid], rules, pid, pos, labels, [])
            except ValueError as error:
                if str(error) != 'No scoring events supplied' or '|Team ' not in lines[pid]:
                    raise
                result = {'total': 0}
            delta = compare(score, result['total'])
        except (ValueError, KeyError, ArithmeticError, TypeError):
            continue
        checked += 1
        if delta['difference']:
            differences.append(dict(id=pid, name=' '.join(str(meta.get('name','')).split())[:80], **delta))
    return dict(version=1, checked=checked, available=len(scores),
                differences=sorted(differences, key=lambda x:(-abs(x['difference']),x['id'])))


def collect(root, league, season, week, evidence, *, refresh=False):
    cache = root/'artifacts/top-performance-cache'
    name = {'60206':'ADL','22686':'FAFL'}[str(league)]
    if not evidence.get('digest') or any(str(evidence[k]) != str(v) for k,v in
            [('week',week), ('season',season), ('league_id',league)]):
        raise ValueError('Unverified score snapshot')
    meta = json.loads((cache/f'{season}-players-{league}.json').read_bytes())
    players = {p['id']:p for p in array(meta['players']['player'])}
    rules = json.loads((cache/f'{name}-{season}-rules.json').read_bytes())['rules']
    labels = json.loads((root/'data/trophy_room/mfl-stat-labels.json').read_bytes())
    source = cache/f'mfl-events-{season}-{int(week):02}.txt'
    if source.exists() and not refresh:
        events = source.read_bytes().decode()
    else:
        import urllib.request
        url = f'https://api.myfantasyleague.com/fflnetdynamic{season}/live_stats_idp_{int(week):02}.txt'
        with guarded_open(urllib.request.urlopen, url, timeout=6) as response:
            events = response.read(4000000).decode()
    if refresh and not any(line.partition('|')[0] in evidence['scores'] for line in events.splitlines()):
        raise ValueError('MFL event feed missing score records')
    applied = {}
    if refresh:
        from mfl_changes import load_news, corrected_events
        news = load_news(season, league)
        events, applied = corrected_events(events, news.get(int(week), {}), evidence['scores'],
                                          players, rules, labels, season, league, int(week))
    report = audit(evidence['scores'], players, events, rules, labels)
    if refresh:
        report['siteNewsAvailable'] = int(week) in news
        report['siteNewsApplied'] = applied
    report['eventSource'] = 'fresh MFL request' if refresh or not source.exists() else 'cached'
    report['eventTimestamp'] = next((line.split('|')[1] for line in events.splitlines()
                                     if line.startswith('DATE|')), None)
    report['digest'] = evidence['digest']
    return report
