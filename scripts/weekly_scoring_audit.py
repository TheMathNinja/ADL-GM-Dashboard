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



def diagnose(scores, players, events, rules, labels, changes, differences, season, lid, week):
    """Compare the unmodified events and both ends of each Site News change.

    Only attribute a difference when a unique player and all component edits
    agree. Never change the official scores or the event publication path.
    """
    from collections import Counter, defaultdict
    from mfl_changes import CODES, identity
    from mfl_stat_details import raw_stats, details_from_raw
    stats, _ = raw_stats(events)
    counts = Counter(line.partition('|')[0] for line in events.split('\n'))
    ids = defaultdict(list)
    for pid in stats.keys() | scores.keys():
        ids[identity(players.get(pid, {}).get('name', ''))].append(pid)
    pending, feed, gaps = [], [], []
    unexplained = {r['id']:r for r in differences}
    for key, edits in changes.items():
        if not key or len(ids[key]) != 1:
            gaps.append(key or 'unknown')
            continue
        pid = ids[key][0]
        meta = players.get(pid, {})
        name = ' '.join(str(meta.get('name','')).split())[:80]
        pos = meta.get('position')
        pos = {'K':'PK','P':'PN'}.get(pos,pos)
        if (pid not in scores or counts[pid] != 1 or not stats.get(pid)
                or not any(pos in g['positions'].split('|') for g in rules['positionRules'])
                or len({e[0] for e in edits}) != len(edits)):
            gaps.append(name)
            continue
        # MFL announces generic fumbles without specifying offense, defense
        # or returns. These are distinct scoring codes (e.g. 2026 W5 Tracy).
        if any(label == 'Fumbles' for label,_,_ in edits):
            gaps.append(name+' (fumble phase not specified)')
            continue
        original = stats[pid]
        before, after = original.copy(), original.copy()
        stale = False
        try:
            for label, old, new in edits:
                code = CODES[label]
                value = int(original.get(code, 0))
                if code in ('TK','AS'):
                    defense = int(original.get(code+'D', 0))
                    value = value-defense if label.startswith('Special Teams') else defense
                if value not in (old,new):
                    raise ValueError('Incompatible raw event')
                stale |= value != new
                for fields, target in ((before,old),(after,new)):
                    fields[code] = str(int(fields.get(code,0))+target-value)
                    if code in ('TK','AS') and not label.startswith('Special Teams'):
                        fields[code+'D'] = str(target)
            def points(fields):
                line = pid+'|'+'|'.join(k+' '+v for k,v in fields.items())
                return details_from_raw(line,rules,{pid:pos},season,lid,week,labels)[pid]['total']
            prior, corrected, raw = points(before), points(after), points(original)
            official = float(scores[pid])
            if not all(map(math.isfinite,(prior,corrected,raw,official))):
                raise ValueError('Invalid totals')
        except (KeyError, ValueError, ArithmeticError, TypeError):
            gaps.append(name)
            continue
        row = dict(id=pid,name=name,official=official,raw=raw,prior=prior,
                   corrected=corrected,changes=edits)
        discrepancy = unexplained.get(pid)
        if discrepancy and discrepancy['calculated'] != raw:
            # Independent calculators disagree. Do not mask this with a notice.
            continue
        if prior == corrected == official and stale:
            gaps.append(name+' (no net point change)')
            continue
        if official == corrected:
            if stale:
                feed.append(row)
        elif official == prior and prior != corrected:
            pending.append(row)
        else:
            unexplained[pid] = dict(id=pid,name=name,**compare(official,corrected))
            continue
        unexplained.pop(pid,None)
    return dict(missingFromMFL=pending, eventFeedOnly=feed,
                unexplained=list(unexplained.values()), unverifiedNotices=gaps)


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
    original = events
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
        if report['siteNewsAvailable']:
            report['reconciliation'] = diagnose(evidence['scores'],players,original,rules,labels,
                news[int(week)],report['differences'],season,league,int(week))
    report['eventSource'] = 'fresh MFL request' if refresh or not source.exists() else 'cached'
    report['eventTimestamp'] = next((line.split('|')[1] for line in events.splitlines()
                                     if line.startswith('DATE|')), None)
    report['digest'] = evidence['digest']
    return report
