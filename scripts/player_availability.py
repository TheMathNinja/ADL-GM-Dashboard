"""Week-specific availability gates shared by live and pregame forecasts.
Keep earned points; never infer absence from a missing Sharks projection.
"""
UNAVAILABLE = frozenset({'H','S','O','I','IR','IR-R','PUP','NFI','IR-PUP','IR-NFI'})
ALIASES = {'HOLDOUT':'H','HOLD OUT':'H','SUSPENDED':'S','OUT':'O','INACTIVE':'I',
 'INJURED RESERVE':'IR','INJURED RESERVE - DESIGNATED FOR RETURN':'IR-R',
 'HEALTHY':'','ACTIVE':'','QUESTIONABLE':'Q','DOUBTFUL':'D','PROBABLE':'P','BYE WEEK':'BYE'}

def status_code(value):
    raw=str(value or '').strip().upper().replace('(', '').replace(')', '')
    return ALIASES.get(raw,raw)

def unavailable_status(value):
    return status_code(value) in UNAVAILABLE

def unavailable(player):
    return player.get('gameStatus')=='Bye' or unavailable_status(player.get('injuryStatus'))

def remaining_exposure(player):
    if player.get('gameStatus')=='Final' or unavailable(player):return 0.
    return max(0.,min(1.,float(player.get('projectionSeconds',player.get('seconds',0)))/3600))

def weekly_metadata(collector,metadata,week):
    """Use only this week's report; a missing report must not silently erase flags."""
    report=collector.get('injuries',f'&W={week}',ttl=0)
    if str(report.get('week'))!=str(week) or not isinstance(report.get('injury'), (list,dict)):
        raise ValueError('Wrong or incomplete MFL injury report')
    result={pid:{**p,'injuryStatus':'','injuryDetails':''} for pid,p in metadata.items()}
    rows=report.get('injury',[]);rows=rows if isinstance(rows,list) else [rows]
    for row in rows:
        pid=row.get('id')
        if pid in result:result[pid].update(injuryStatus=status_code(row.get('status')),injuryDetails=row.get('details',''))
    return result

def historical_metadata(metadata, details, week, existing=None):
    """Prefer this week's MFL stat club. Preserve it through later transactions."""
    from nfl_teams import MFL_TEAMS, mfl_team
    existing = existing or {}
    saved = {}
    if existing.get('week') == week and existing.get('final'):
        for team in existing.get('teams', []):
            for player in team['starters'] + team['bench']:
                if player.get('weeklyNFLTeam'):
                    saved[player['id']] = player['weeklyNFLTeam']
    result = {}
    for pid, info in metadata.items():
        detail = details.get(pid) or {}
        team = mfl_team(detail.get('nflTeam')) if detail.get('week') == week else None
        if team not in MFL_TEAMS:
            team = saved.get(pid)
        result[pid] = dict(info, team=team, weeklyNFLTeam=team) if team in MFL_TEAMS else info
    return result
