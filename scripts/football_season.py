"""Shared Eastern season boundary for league jobs and offline runs."""
if __package__:
    from .mfl_budget import guarded_open
else:
    from mfl_budget import guarded_open
from datetime import date, datetime, timedelta
from functools import lru_cache
import json
from urllib.request import urlopen
import os
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")


def season_year(now):
    local = now.astimezone(EASTERN)
    return local.year - (local.month == 1)


def current_season():
    if "CURRENT_SEASON" in os.environ:
        return int(os.environ["CURRENT_SEASON"])
    return season_year(datetime.now(EASTERN))


def schedule_dates(payload, year):
    """Map league weeks to the first Thursday after the last scheduled kickoff."""
    dates = {}
    for item in payload['fullNflSchedule']['nflSchedule']:
        week = int(item['week'])
        if week > 17:
            continue
        games = item['matchup']
        if week < 1 or week in dates or not 10 <= len(games) <= 16:
            raise ValueError('Unexpected MFL week or game count')
        teams = [team['id'] for game in games for team in game['team']]
        if len(teams) != 2 * len(games) or len(set(teams)) != 2 * len(games) or not all(teams):
            raise ValueError('Invalid NFL team coverage')
        days = [datetime.fromtimestamp(int(g['kickoff']), EASTERN).date() for g in games]
        if any(not date(year, 8, 1) <= d <= date(year+1, 1, 31) for d in days):
            raise ValueError('MFL returned kickoffs from the wrong season')
        last = max(days)
        dates[week] = last + timedelta(days=(3-last.weekday()) % 7 or 7)
    if sorted(dates) != list(range(1, 18)) or any(
            dates[w] >= dates[w+1] for w in range(1, 17)):
        raise ValueError('Missing or overlapping MFL weeks')
    return dates


@lru_cache(maxsize=2)
def correction_dates(year):
    # Preserve the active season's verified MFL calendar during migration.
    if year == 2026:
        return {w: datetime(2026, 9, 17).date()+timedelta(weeks=w-1) for w in range(1,18)}
    url = f'https://api.myfantasyleague.com/{year}/export?TYPE=nflSchedule&W=ALL&JSON=1'
    with guarded_open(urlopen, url, timeout=20) as response:
        return schedule_dates(json.load(response), year)


def scheduled_week(day, year):
    if 2 <= day.month < 8:
        return None
    thursday = day + timedelta(days=3-day.weekday())
    return next((w for w, due in correction_dates(year).items() if due == thursday), None)
