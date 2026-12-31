"""Write and verify one finalized postseason slate using MFL's schedule editor."""
if __package__:
    from .mfl_budget import guarded_open
else:
    from mfl_budget import guarded_open
from football_season import current_season
import collections
import http.cookiejar
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOSTS = {'ADL': ('www46', '60206'), 'FAFL': ('www43', '22686')}


def schedule_rows(plan):
    rows = [(g['away'], g['home']) for g in plan['games']]
    rows += [(team, 'BYE') for team in plan['byes']]
    rows += [(g['third'], 'BYE') for g in plan['games'] if g['third']]
    if sorted(t for row in rows for t in row if t != 'BYE') != [f'{n:04}' for n in range(1, 33)]:
        raise ValueError('Slate must account for each franchise once')
    return rows


def sync(plan, previous_plan=None, *, completed=False, original_plan=None, order_only=False, preserve_sides=False):
    host, league_id = HOSTS[plan['league']]
    season = current_season()
    if str(plan['leagueId']) != league_id or plan['season'] != season:
        raise ValueError('Wrong league or season')
    week = plan['week']
    if preserve_sides and not order_only:
        raise ValueError('Existing sides require reorder-only mode')
    if not (1 if preserve_sides else 13) <= week <= 17 or plan['officialThroughWeek'] != week - (0 if completed else 1):
        raise ValueError('Wrong postseason week')
    base = f'https://{host}.myfantasyleague.com/{season}/'
    body = urllib.parse.urlencode({
        'USERNAME': os.environ['MFL_USERNAME'],
        'PASSWORD': os.environ['MFL_PASSWORD'], 'XML': '1',
    }).encode()
    def login():
        # Retain MFL's companion cookies across login and commissioner mode.
        jar = http.cookiejar.CookieJar()
        client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        with guarded_open(client.open, f'https://api.myfantasyleague.com/{season}/login', body, timeout=30) as response:
            token = ET.fromstring(response.read()).get('MFL_USER_ID')
        if not token:
            raise RuntimeError('MFL commissioner login failed')
        for cookie in list(jar):
            if cookie.name == 'MFL_USER_ID':
                jar.clear(cookie.domain, cookie.path, cookie.name)
        jar.set_cookie(http.cookiejar.Cookie(
            0, 'MFL_USER_ID', urllib.parse.quote(token, safe=''), None, False,
            '.myfantasyleague.com', True, True, '/', True, True, None,
            True, None, None, {}, False))
        return client

    opener = login()

    def get(path, fields=None):
        data = None if fields is None else urllib.parse.urlencode(fields).encode()
        request = urllib.request.Request(base + path, data=data, headers={
            'Cache-Control': 'no-cache',
        })
        with guarded_open(opener.open, request, timeout=30) as response:
            return response.read().decode(errors='replace')

    get(f'logout?L={league_id}&BECOME=0000')

    def snapshot():
        schedule = json.loads(get(f'export?TYPE=schedule&L={league_id}&W={week}&JSON=1'))
        data = schedule['schedule']['weeklySchedule']
        if int(data['week']) != week:
            raise RuntimeError('MFL returned the wrong schedule week')
        pairs = []
        for game in data.get('matchup', []):
            sides = game['franchise']
            if len(sides) != 2:
                raise RuntimeError('Unexpected MFL matchup shape')
            if any(side['id'] == 'BYE' for side in sides):
                pairs.append(tuple(sorted(side['id'] for side in sides)))
            else:
                if {side.get('isHome') for side in sides} != {'0', '1'}:
                    raise RuntimeError('Missing MFL home/away flags')
                pairs.append(tuple(side['id'] for side in sorted(sides, key=lambda s: s['isHome'])))
        return pairs

    rows = schedule_rows(plan)
    existing = snapshot()
    if preserve_sides:
        # Gameday identifies the two clubs, MFL owns home-field assignments.
        sides = {frozenset(pair): pair for pair in existing}
        if any(frozenset(pair) not in sides for pair in rows):
            raise RuntimeError(f'Week {week} opponents differ from Gameday')
        rows = [sides[frozenset(pair)] for pair in rows]
    expected = collections.Counter(rows)
    same_pairs = collections.Counter(existing) == expected
    if order_only and ((completed and not preserve_sides) or not same_pairs):
        raise RuntimeError('Reordering requires exactly the published matchups and byes')

    def matches(actual):
        # Only explicit history runs reorder completed games. MFL may
        # group BYE placeholders separately from the displayed games.
        return collections.Counter(actual) == expected and (
            (completed and not preserve_sides) or [p for p in actual if p[1] != 'BYE'] ==
            [p for p in rows if p[1] != 'BYE'])

    baseline = None

    def results_match(*, check_results=True):
        nonlocal baseline
        data = json.loads(get(f'export?TYPE=weeklyResults&L={league_id}&W={week}&JSON=1'))['weeklyResults']
        if int(data['week']) != week:
            raise RuntimeError('MFL returned the wrong scoring week')
        games = data['matchup']
        franchises = {team['id']: team for game in games for team in game['franchise'] if team['id'] != 'BYE'}
        if preserve_sides:
            # Capture every official score and result before the edit, including
            # byes. Never infer or rewrite historical W/L/T from current rules.
            if set(franchises) != {f'{n:04}' for n in range(1,33)}:
                raise RuntimeError('Incomplete historical results')
            actual = collections.Counter(frozenset(t['id'] for t in g['franchise']) for g in games)
            if actual != collections.Counter(map(frozenset, rows)):
                raise RuntimeError('Results do not match the live schedule')
            values = {fid:(team['score'],team.get('result')) for fid,team in franchises.items()}
            if baseline is None:
                baseline = values
            return values == baseline
        scores = plan['scores']
        if set(franchises) != set(scores) or any(
            score is None or abs(float(franchises[fid]['score']) - score) > .001
            for fid, score in scores.items()
        ):
            raise RuntimeError(f'MFL Week {week} scores differ from the complete bracket scores')
        if not check_results:
            return True
        for away, home in rows:
            if home == 'BYE':
                if franchises[away].get('result') not in (None, ''):
                    return False
            else:
                a, h = scores[away], scores[home]
                want = ('W', 'L') if a > h else ('L', 'W') if a < h else ('T', 'T')
                if (franchises[away].get('result'), franchises[home].get('result')) != want:
                    return False
        actual_pairs = {frozenset(team['id'] for team in game['franchise'])
                        for game in games if all(team['id'] != 'BYE' for team in game['franchise'])}
        return actual_pairs == {frozenset(pair) for pair in rows if pair[1] != 'BYE'}

    def verify_results():
        for attempt in range(6):
            if results_match():
                print(f'Verified Week {week} MFL results and unchanged scores for all 32 teams')
                return
            if attempt < 5:
                time.sleep(5)
        raise RuntimeError(f'MFL Week {week} results did not reflect the verified schedule')

    if matches(existing):
        if completed:
            verify_results()
        print(f'Week {week} already matches and was verified')
        return
    known = [collections.Counter(schedule_rows(candidate))
             for candidate in (previous_plan, original_plan) if candidate is not None]
    if (completed or existing) and not same_pairs and collections.Counter(existing) not in known:
        raise RuntimeError(f'MFL Week {week} differs from the previously published slate; review required')

    kickoffs = []
    if completed:
        results_match(check_results=False)
    else:
        with guarded_open(urllib.request.urlopen,
            f'https://api.myfantasyleague.com/{season}/export?TYPE=nflSchedule&W={week}&JSON=1',
            timeout=30,
        ) as response:
            nfl = json.load(response)['nflSchedule']
        kickoffs = [int(game['kickoff']) for game in nfl['matchup']]
        if int(nfl['week']) != week or not kickoffs or min(kickoffs) <= time.time():
            raise RuntimeError(f'MFL Week {week} kickoff has passed or could not be verified')

    match = None
    for attempt in range(3):
        if attempt:
            time.sleep(5)
        if attempt == 2:
            # A single clean session before any submission. HTTP errors propagate.
            opener = login()
            get(f'logout?L={league_id}&BECOME=0000')
        document = get(f'csetup?L={league_id}&C=WEEKSCHED&W={week}')
        match = re.search(r'<form action="csetup" method="post" name="sched">(.*?)</form>', document, re.S)
        if match:
            break
        if 'Access Denied' in document or '403 Forbidden' in document:
            raise RuntimeError('MFL schedule access denied')
        reason = ('commissioner mode required' if 'Commissioner Access Required' in document
                  else 'unrecognized schedule form' if 'name="sched"' in document
                  else 'no schedule form')
        print(f'Week {week} editor read {attempt+1}: {reason}. No schedule submitted.')
    if not match:
        raise RuntimeError('MFL commissioner schedule editor unavailable')
    form = match[1]
    fields = dict(re.findall(r'<input type="hidden" name="([^"]+)"(?: id="[^"]+")? value="([^"]*)"', form))
    if (fields.get('LEAGUE_ID'), fields.get('W'), fields.get('C')) != (league_id, str(week), 'WEEKSCHED'):
        raise RuntimeError('MFL form target differs from plan')
    row_count = max(int(fields['ROWS']), len(rows))
    fields.update(ROWS=str(row_count), SUBMIT='Save Matchups', ADD_GAMES='0')
    for i, (away, home) in enumerate(rows + [('BYE', 'BYE')] * (row_count - len(rows))):
        fields[f'AWAY_{i}'] = away
        fields[f'HOME_{i}'] = home
    if snapshot() != existing or (kickoffs and min(kickoffs) <= time.time()):
        raise RuntimeError('MFL slate or kickoff state changed during preparation')
    response = get('csetup', fields)
    saved = matches(snapshot())
    if completed and not saved:
        for _ in range(4):
            time.sleep(5)
            if matches(snapshot()):
                saved = True
                break
    if not saved or (not completed and f'Week {week} Schedule Saved' not in response):
        headings = [re.sub(r'<[^>]+>', '', heading).strip()
                    for heading in re.findall(r'<h[1-3][^>]*>(.*?)</h[1-3]>', response, re.S | re.I)]
        status = ' / '.join(headings[:3])
        raise RuntimeError(f'MFL Week {week} save/readback was not verified: {status}')
    if completed:
        verify_results()
    print(f'Verified Week {week} schedule in MFL: {len(rows)} rows')


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    from preview import plan as build_plan

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--league', required=True, choices=HOSTS)
    parser.add_argument('--official-week', required=True, type=int)
    parser.add_argument('--previous-bracket', type=Path)
    parser.add_argument('--verified-plan', type=Path)
    parser.add_argument('--reconcile-completed', action='store_true')
    parser.add_argument('--order-only', action='store_true')
    args = parser.parse_args()
    host, league_id = HOSTS[args.league]
    bracket = json.loads(Path('docs/playoff-picture/bracket-data.json').read_text(encoding='utf-8'))
    season = current_season()
    if bracket['season'] != season:
        raise ValueError('Wrong bracket season')
    if bracket['league'] != args.league:
        raise ValueError('Wrong bracket league')
    with guarded_open(urllib.request.urlopen,
        f'https://{host}.myfantasyleague.com/{season}/export?TYPE=league&L={league_id}&JSON=1',
        timeout=30,
    ) as response:
        directory = json.load(response)
    previous = None
    if args.previous_bracket:
        raw_previous = json.loads(args.previous_bracket.read_text(encoding='utf-8'))
        if (raw_previous.get('league'), raw_previous.get('season')) != (bracket['league'], bracket['season']):
            raise ValueError('Previous bracket belongs to a different league or season')
        if raw_previous.get('completedWeek') == args.official_week:
            previous = build_plan(raw_previous, directory, args.official_week,
                                  completed=args.reconcile_completed, reconcile=args.reconcile_completed)
    current = build_plan(bracket, directory, args.official_week,
                         completed=args.reconcile_completed, reconcile=args.reconcile_completed)
    original = (build_plan(bracket, directory, args.official_week, completed=True)
                if args.reconcile_completed else None)
    # The preliminary MFL slate predates the dashboard's Wild Card tie correction.
    # Accept only the exact former publication, with the normal kickoff and verification guards.
    if (args.league == 'ADL' and bracket['season'] == 2026 and args.official_week == 14
            and not args.reconcile_completed and previous is not None):
        original = json.loads(Path('data/preliminary_week15_2026.json').read_text())
    sync(current, previous_plan=previous, completed=args.reconcile_completed, original_plan=original, order_only=args.order_only)
    if args.verified_plan:
        args.verified_plan.write_text(json.dumps(current), encoding='utf-8')
