"""Use NFL kickoff times and scoreboard states to gate live collections."""
import datetime as dt
import json
import time
import urllib.request
from zoneinfo import ZoneInfo

SCOREBOARD = 'https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard'
FRESH_SECONDS = 45
FINAL_GRACE = dt.timedelta(minutes=12)
_cached = {}
_recently_live = {}
EASTERN = ZoneInfo('America/New_York')


def games(season, game_day=None):
    key = (season, game_day)
    cached = _cached.get(key)
    now = time.monotonic()
    if cached and now - cached[0] < FRESH_SECONDS:
        return cached[1]
    query = f'dates={game_day:%Y%m%d}' if game_day else f'dates={season}&seasontype=2&limit=1000'
    try:
        with urllib.request.urlopen(f'{SCOREBOARD}?{query}', timeout=8) as response:
            events = json.load(response)['events']
        if not isinstance(events, list) or (not events and game_day is None):
            raise ValueError('NFL schedule is empty or invalid')
    except (OSError, ValueError, KeyError, TypeError):
        if cached and now - cached[0] < 600:
            return cached[1]
        raise
    _cached[key] = (now, events)
    return events


def coverage_due(events, now, lead_minutes=5):
    due = False
    for game in events:
        kickoff = dt.datetime.fromisoformat(game['date'].replace('Z', '+00:00'))
        status = game['status']['type']
        state = status['state']
        game_id = game['id']
        if state == 'in' and not status.get('completed'):
            _recently_live[game_id] = now
            due = True
        if (state == 'post' and status.get('completed') is True
                and game_id in _recently_live and now - _recently_live[game_id] <= FINAL_GRACE):
            due = True
        if state == 'pre' and status['name'] not in {'STATUS_POSTPONED', 'STATUS_CANCELED', 'STATUS_CANCELLED'}:
            if -dt.timedelta(minutes=75) <= kickoff - now <= dt.timedelta(minutes=lead_minutes):
                due = True
    return due


def active(now, season, lead_minutes=5):
    local = now.astimezone(EASTERN)
    days = [local.date()]
    if local.hour < 6:
        days.append(local.date() - dt.timedelta(days=1))
    for day in days:
        try:
            if coverage_due(games(season, day), now, lead_minutes):
                return True
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return coverage_due(games(season), now, lead_minutes)
