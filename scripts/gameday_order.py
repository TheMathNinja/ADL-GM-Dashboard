"""Reorder MFL's existing pairs only, using the published Gameday renderer."""
import argparse
import json
import math
from pathlib import Path
import subprocess

from football_season import current_season
from write_mfl import HOSTS, sync

ROOT = Path('docs/bonus-games')
ORDER = """
globalThis.BonusLiveWatchCore = {};
require('./docs/assets/weekly-matchups.js');
const {pairs,orderGames,conferenceColumns}=globalThis.WeeklyMatchupsCore;
const {teams,week,conf,games}=JSON.parse(require('fs').readFileSync(0,'utf8'));
const entries=orderGames(pairs(teams),week,games,conf).map(clubs=>({clubs}));
const cross=e=>week===17 && new Set(e.clubs.map(t=>conf[t.id])).size>1;
const cards=entries.filter(cross).concat(conferenceColumns(entries.filter(e=>!cross(e)),conf));
console.log(JSON.stringify(cards.map(e=>e.clubs.map(t=>t.id))));
"""


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def build(league, season, week, historical):
    data = read(ROOT / f'matchups/week-{week:02}.json')
    if (data['league'], data['season'], data['week'], data['final']) != (league, season, week, historical):
        raise ValueError('Wrong Gameday league, season, week or completion state')
    context = (ROOT / 'gameday-context.js').read_text()
    conf = json.JSONDecoder().raw_decode(context.split('const CONFERENCES=', 1)[1])[0]
    teams = data['teams']
    ids = {t['id'] for t in teams}
    if len(ids) != 32 or len(teams) != 32 or set(conf) != ids or set(conf.values()) != {'NFC','AFC'}:
        raise ValueError('Invalid Gameday identities')
    opponents = {t['id']: t['opponentIds'] for t in teams}
    for t in teams:
        rivals = opponents[t['id']]
        if week <= 12 and (len(rivals) != 1 or not math.isfinite(t['elo'])):
            raise ValueError('Missing regular season matchup or Elo')
        if len(rivals) > 1 or any(opponents[r] != [t['id']] or r == t['id'] for r in rivals):
            raise ValueError('Inconsistent opponents')
    games = []
    if week > 12:
        bracket = read(Path('docs/playoff-picture/bracket-data.json'))
        if (bracket['league'], bracket['season']) != (league, season):
            raise ValueError('Wrong playoff bracket')
        games = [g for g in bracket['games'] if g['week'] in (13, week)]
        if not any(g['week'] == week for g in games):
            raise ValueError('Missing round')
    projected = [{k:t.get(k) for k in ('id','name','elo','opponentIds')} for t in teams]
    pairs = json.loads(subprocess.check_output(['node','-e',ORDER], text=True,
                       input=json.dumps(dict(teams=projected,week=week,conf=conf,games=games))))
    return dict(league=league,leagueId=HOSTS[league][1],season=season,week=week,
                officialThroughWeek=week if historical else week-1,
                games=[dict(away=a,home=b,third=None) for a,b in pairs],
                byes=[k for k,v in opponents.items() if not v])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('league', choices=HOSTS)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--after',type=int,choices=range(12))
    mode.add_argument('--opener',action='store_true')
    mode.add_argument('--history',action='store_true')
    args = parser.parse_args()
    season = current_season()
    index = read(ROOT / 'matchups/index.json')
    if args.opener and (index['season'] != season or index['currentWeek'] != 1):
        return
    if (index['season'],index['league']) != (season,args.league):
        raise ValueError('Wrong matchup index')
    if args.history:
        weeks = range(1,min(index['publishedThroughWeek'],17)+1)
    else:
        week = 1 if args.opener else args.after+1
        if week != index['currentWeek']:
            raise ValueError('Unexpected rollover week')
        weeks = [week]
    for week in weeks:
        plan = build(args.league,season,week,args.history)
        sync(plan,completed=args.history,order_only=True,preserve_sides=True)


if __name__ == '__main__':
    main()
