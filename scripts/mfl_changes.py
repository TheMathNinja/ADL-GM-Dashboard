"""Overlay MFL Site News on frozen IDP data only when verified by playerScores."""
import html
import re
import urllib.request
from collections import defaultdict
from mfl_budget import guarded_open
from mfl_stat_details import raw_stats, details_from_raw

CODES = {'Tackles':'TK', 'Assists':'AS', 'Special Teams Tackles':'TK',
         'Special Teams Assists':'AS', 'Quarterback Hits':'QH', 'Passes Defended':'PD',
         'Tackles For A Loss':'TKL', 'Pass Targets':'TGT', 'Fumbles':'FUO',
         'Own Fumble Recoveries':'OFC', 'Forced Fumbles':'FF',
         'Interception Return Yards':'ICY', 'Kickoff Return Yards':'KY'}


def identity(name):
    return re.sub('[^a-z0-9]', '', ' '.join(reversed(name.split(', '))).lower())


def parse_news(text):
    changes = defaultdict(lambda: defaultdict(list))
    for article in re.split(r'<th[^>]*>', text, flags=re.I):
        header = re.match(r'\s*Stat Changes for Week #(\d+)\s', article)
        if not header:
            continue
        week = int(header[1])
        for item in re.findall(r'<li>(.*?)</li>', article.split('</td>')[0], re.S | re.I):
            match = re.fullmatch(r'(.+?): from (-?\d+) to (-?\d+) (.+)\.', html.unescape(item.strip()))
            if match and match[4] in CODES:
                changes[week][identity(match[1])].append((match[4], int(match[2]), int(match[3])))
    return dict(changes)


def read_news(season, lid):
    host = {'60206':'www46', '22686':'www43'}[str(lid)]
    url = f'https://{host}.myfantasyleague.com/{season}/site_news?L={lid}'
    with guarded_open(urllib.request.urlopen, url, timeout=20) as response:
        news = parse_news(response.read(4000000).decode('utf8', 'replace'))
    return news


def corrected_events(raw, changes, scores, players, rules, labels, season, lid, week):
    stats, _ = raw_stats(raw)
    ids = defaultdict(list)
    for pid in stats.keys() | scores.keys():
        if pid in players:
            ids[identity(players[pid].get('name',''))].append(pid)
    replacements, applied = {}, {}
    for key, edits in changes.items():
        if not key or len(ids[key]) != 1:
            continue
        pid = ids[key][0]
        if pid not in stats or pid not in scores or not players[pid].get('position'):
            continue
        if len(set(label for label, _, _ in edits)) != len(edits):
            continue
        original = stats[pid]
        values = original.copy()
        for label, old, new in edits:
            code = CODES[label]
            if not all(re.fullmatch(r'-?\d+', original.get(k, '0')) for k in (code, code+'D')):
                break
            base = int(original.get(code, 0))
            # MFL rolls special teams into the combined TK and AS fields.
            if code in ('TK','AS'):
                defense = int(original.get(code+'D', 0))
                base = base-defense if label.startswith('Special Teams') else defense
            if base != old:
                break
            values[code] = str(int(values.get(code, 0)) + new-old)
        else:
            def line(fields):
                return pid+'|'+'|'.join(k+' '+v for k,v in fields.items())
            def points(fields):
                pos = players[pid]['position']
                return details_from_raw(line(fields), rules, {pid:pos}, season, lid, week, labels)[pid]['total']
            # Notices may be optional, already reflected or not yet adopted.
            if points(values) == float(scores[pid]):
                replacements[pid] = line(values)
                applied[pid] = dict(rawTotal=points(original), changes=edits)
            elif points(original) == float(scores[pid]):
                print(f'::warning::Week {week} MFL {pid}: Site News differs from official scoring. Keeping official score.')
    return '\n'.join(replacements.get(row.partition('|')[0],row) for row in raw.split('\n')), applied


def load_news(season, lid):
    try:
        news = read_news(season, lid)
        if not news:
            print('::warning::No weekly MFL Site News changes found')
        return news
    except (OSError, ValueError, RuntimeError) as error:
        print('::warning::MFL Site News unavailable:', type(error).__name__)
        return {}


def read_events(season, week):
    url = f'https://api.myfantasyleague.com/fflnetdynamic{season}/live_stats_idp_{week:02d}.txt'
    with guarded_open(urllib.request.urlopen, url, timeout=20) as response:
        raw = response.read(4000000).decode()
    if not raw_stats(raw)[0]:
        raise ValueError('Empty MFL raw scoring feed')
    return raw


def final_details(raw, news, scores, players, rules, labels, season, lid, week):
    fixed, applied = corrected_events(raw, news.get(week, {}), scores, players, rules,
                                      labels, season, lid, week)
    positions = {pid: p['position'] for pid,p in players.items() if p.get('position')}
    details = details_from_raw(fixed, rules, positions, season, lid, week, labels)
    for pid, evidence in applied.items():
        details[pid].update(siteNews=evidence, source='MFL raw stats + Site News + league rules')
    missing = [pid for pid,score in scores.items() if details.get(pid, {}).get('total') != score]
    if missing:
        print(f'::warning::Week {week} unmatched MFL player scores: {len(missing)}')
    return details
