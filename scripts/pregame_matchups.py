"""Cached Gameday context from the same league's MFL reports."""
if __package__:
    from .mfl_budget import guarded_open
else:
    from mfl_budget import guarded_open
import json
import re
from fractions import Fraction
from urllib.request import urlopen

from nfl_teams import MFL_TEAMS, mfl_team


def ranked(groups, *, highest_first=True):
    result = {}
    for position, entries in groups.items():
        ranks = []
        for column in zip(*entries.values()):
            order = sorted(column, reverse=highest_first)
            ranks.append({value: i for i, value in reversed(list(enumerate(order, 1)))})
        for key, (total, average) in entries.items():
            result[key, position] = [ranks[0][total], ranks[1][average]]
    return result


def player_ranks(players, meta):
    groups = {}
    for pid, weeks in players.items():
        position = meta.get(pid, {}).get('position')
        scores = [Fraction(str(row[0])) for row in weeks if row and row[0] is not None]
        if scores and position:
            total = sum(scores)
            groups.setdefault(position, {})[pid] = total, total / len(scores)
    return {pid: [position, *pair] for (pid, position), pair in ranked(groups).items()}


def allowed_report(html):
    positions = re.findall(r'>([A-Z]+) Tot</a>', html)
    groups = {pos: {} for pos in positions}
    for row in html.split('</tr>'):
        match = re.search(r'TEAM=([A-Z]+)&POS=QB', row)
        if match:
            team = mfl_team(match[1], strict=True)
            values = re.findall(r'<td class="points">(-?[\d.]+)</td>', row)
            for i, pos in enumerate(positions):
                groups[pos][team] = float(values[2*i]), float(values[2*i+1])
    if not groups or any(set(rows) != MFL_TEAMS for rows in groups.values()):
        raise ValueError('Incomplete MFL points allowed')
    ranks = ranked(groups, highest_first=False)
    return {team: {pos: [*rows[team], *ranks[team, pos]] for pos, rows in groups.items()}
            for team in sorted(MFL_TEAMS)}


def schedule_report(html):
    games = {}
    for row in html.split('</tr>'):
        match = re.search(r'W=(\d+)&amp;MATCHUP=([A-Z]+),([A-Z]+)', row)
        if not match or 'Final' in row:
            continue
        weather = re.search(r'href="(https?://www\.weather\.com/weather/tenday/l/\w+)"', row)
        link = weather[1] if weather else 'Dome' if '(Dome)' in row else None
        away, home = (mfl_team(code, strict=True) for code in match.groups()[1:])
        week = games.setdefault(match[1], {})
        week[away] = ['@'+home, link]
        week[home] = [away, link]
    return games


def publish(out, manifest):
    season, league = manifest['season'], manifest['league']
    through = manifest['publishedThroughWeek']
    server, lid = {'ADL': ('www46', '60206'), 'FAFL': ('www43', '22686')}[league]

    def read(path):
        with guarded_open(urlopen, f'https://{server}.myfantasyleague.com/{season}/{path}', timeout=15) as response:
            return response.read().decode('utf8', errors='replace')

    # A report outage must not interrupt publication of scores or discard a good cache.
    try:
        games = schedule_report(read(f'pro_schedule?L={lid}'))
        if not games:
            raise ValueError('No upcoming NFL games')
        allowed = allowed_report(read(f'options?L={lid}&O=81&START_WEEK=1&END_WEEK={through}')) if through else {}
    except (OSError, ValueError, IndexError) as error:
        print('Keeping previous Gameday matchup cache:', error)
        return
    result = dict(league=league, season=season, through=through, games=games, allowed=allowed)
    (out/'pregame.json').write_text(json.dumps(result, separators=(',', ':')))
