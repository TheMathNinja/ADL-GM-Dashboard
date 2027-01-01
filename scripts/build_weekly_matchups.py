"""Published-week matchup browser. Historical lineups are never today's rosters."""
import pregame_matchups
import argparse,copy,csv,datetime as dt,json
from pathlib import Path
import os
import numpy as np
from collect_live_bonus import Collector,many,franchises,weekly_opponents,player_projection
from player_availability import weekly_metadata, historical_metadata
from lineup_submissions import get_submissions
from fs_pregame_calibration import load_calibration
from pooled_start_counts import with_start_counts
from live_win_probability import load_model,attach_h2h_probabilities,attach_postseason_probabilities

class MatchupCollector(Collector):
    """Use one spaced retry budget for the batch, not nested retry loops."""
    # Let one shared directory read wait through coordinator contention.
    # No extra outer retries, direct MFL fallback or longer live-score waits.
    directory_timeout = 30
    read_timeouts=(12,20,25,25,25)
    request_spacing=3
    max_retry_delay=30

def attach_probabilities(teams,model,week):
    return attach_h2h_probabilities(teams,model)


def write_postseason_scoring(league, root, out, season, published_through):
    """Publish each postseason outlook's scoring averages from completed weeks."""
    if published_through < 12:
        return
    if league == 'ADL':
        filename = 'weekly_team_metrics.csv'
        final_report = f'ADL_{season}_W13_playoff_and_draft_forecast.html'
        columns = ('franchise_score', 'offense_points', 'defense_points', 'potential_points')
    else:
        filename = 'current_weekly.csv'
        final_report = 'week-13.html'
        columns = ('points', 'off', 'deff', 'potential')
    expected_ids = {f'{i:04}' for i in range(1, 33)}
    end = min(published_through, 16)
    weekly = {week: {} for week in range(13, end + 1)}
    report = (root / 'docs/playoff-picture' / final_report).read_text(encoding='utf8')
    baseline = json.JSONDecoder().raw_decode(report.split('const data=', 1)[1].lstrip())[0]
    totals = {}
    for team in (team for conference in baseline.values() for team in conference):
        fid = team['franchise_id']
        if fid in totals or [row['week'] for row in team['actualDetails']['weeks']] != list(range(1, 13)):
            raise ValueError(f'Invalid final regular-season scoring data for {league}: {fid}')
        totals[fid] = np.array([float(team['pointsTotal']), float(team['off']) * 12,
                                float(team['deff']) * 12, float(team['potentialPointsTotal'])])
    if totals.keys() != expected_ids:
        raise ValueError(f'Incomplete final regular-season scoring data for {league}')
    with (root / 'data' / filename).open(encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            week = int(row['week'])
            if int(row['season']) != season or week not in weekly:
                continue
            fid = row['franchise_id'].zfill(4)
            if fid in weekly[week]:
                raise ValueError(f'Duplicate scoring row for {league} Week {week}: {fid}')
            weekly[week][fid] = tuple(float(row[column]) for column in columns)
    outlooks = {}
    for week, scores in weekly.items():
        if scores.keys() != expected_ids:
            raise ValueError(f'Incomplete scoring rows for {league} Week {week}')
        for fid, points in scores.items():
            totals[fid] += points
        outlooks[str(week)] = [
            dict(franchise_id=fid, **dict(zip(('ppg', 'off', 'deff', 'pot'), totals[fid] / week)))
            for fid in sorted(expected_ids)
        ]
    (out / 'postseason-scoring.json').write_text(
        json.dumps(dict(league=league, season=season, weeks=outlooks),
                   separators=(',', ':'), allow_nan=False), encoding='utf8')


def update_optimal_archive(out, through, season):
    """Keep the legacy Weeks 1–7 browser fallback in sync with final matchups."""
    archive = {}
    for week in range(1, min(7, through) + 1):
        snapshot = json.loads((out / f'week-{week:02}.json').read_text())
        if not snapshot['final'] or snapshot.get('potentialSource') != 'adl-optimal-v1':
            raise ValueError(f'Unverified ADL optimal lineup for Week {week}')
        archive[str(week)] = {t['id']: t['optimalLineup'] for t in snapshot['teams']}
    (out / f'optimal-{season}.json').write_text(json.dumps(archive, separators=(',', ':')))


def weekly_roster_teams(root, season):
    """Optional roster snapshots fill gaps when there was no stat event."""
    source = root / 'data' / f'ext_roster_weekly_snapshots_{season}.csv'
    teams = {}
    if source.exists():
        from nfl_teams import MFL_TEAMS, mfl_team
        with source.open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                team = mfl_team(row['player_team'])
                if team in MFL_TEAMS and int(row['season']) == season:
                    teams.setdefault(int(row['week']), {})[row['player_id']] = team
    return teams


def refresh_final_details(path, details, scores, week):
    """Refresh breakdowns only. Never modify lineup, player or team scores."""
    data = json.loads(path.read_bytes())
    if not data.get('final') or data['week'] != week:
        raise ValueError('Expected a completed matchup')
    changed = False
    for team in data['teams']:
        for player in team['starters'] + team['bench']:
            pid = player['id']
            new = details.get(pid)
            if not new or pid not in scores or new.get('week') != week:
                continue
            if scores[pid] != player['score']:
                print(f"::warning::Week {week} player {pid} archive differs from official score")
                continue
            old = player.get('scoringDetails') or {}
            if new['total'] != player['score'] and old.get('total') == player['score']:
                continue
            if any(old.get(k) != new.get(k) for k in ('rows','total','sourceUpdatedAt','siteNews')):
                player['scoringDetails'] = new
                changed = True
    if changed:
        path.write_text(json.dumps(data, separators=(',', ':'), allow_nan=False), encoding='utf8')
    return details


def write_player_history(out, manifest, weekly, root, details, meta=None):
    """Combine league-wide scores with archived NFL opponents, independent of fantasy ownership."""
    through = manifest['publishedThroughWeek']
    output = out / 'player-history'
    output.mkdir(exist_ok=True)
    previous = {}
    for file in output.glob('*.json'):
        cached = json.loads(file.read_text())
        if cached['league'] == manifest['league'] and cached['season'] == manifest['season']:
            previous.update(cached['players'])
    players = {}
    # nflGame and gameSide are sorted by team code, not venue.
    schedule = root / 'data' / f"nfl_schedule_{manifest['season']}.csv"
    venues = {}
    if schedule.exists():
        with schedule.open(encoding='utf-8-sig') as stream:
            venues = {(int(row['week']), row['mfl_team']): row for row in csv.DictReader(stream)}
    for week in range(1, through + 1):
        snapshot = json.loads((out / f'week-{week:02}.json').read_text(encoding='utf8'))
        if not snapshot['final'] or any(snapshot[k] != manifest[k] for k in ('league', 'season')) or snapshot['week'] != week:
            raise ValueError('Invalid completed week for player history')
        points = weekly[week]
        archived = {p['id']: p for club in snapshot['teams']
                    for p in club['starters'] + club['bench']}
        for pid in sorted(points.keys() | archived.keys()):
            p = archived.get(pid, {})
            raw = details.get(week, {}).get(pid) or {}
            team = raw.get('nflTeam') or p.get('nflTeam')
            fixture = venues.get((week, team))
            if fixture and fixture['home_away'] in ('home', 'away'):
                opponent = ('@' if fixture['home_away'] == 'away' else '') + fixture['opponent']
            else:
                opponent = None
            # weeklyResults uses zero for some absences. Only a numeric
            # playerScores row enters the same denominator as live YTD PPG.
            score = points.get(pid)
            if p.get('gameStatus') == 'Bye' and score is None:
                score = None
                opponent = 'Bye' if team and team != 'FA' else None
            old = previous.get(pid, [])
            prior = old[week-1] if len(old) >= week else None
            events = []
            if prior and prior[0] == score:
                if week not in details or not opponent:
                    opponent = prior[1] or opponent
                events = prior[2]
            if score is not None:
                for source in (raw, p.get('scoringDetails')):
                    if not source or source.get('week') != week or not source.get('rows'):
                        continue
                    rows = [[r['event'], r['points']] for r in source['rows']]
                    if not events and abs(sum(r[1] for r in rows) - source['total']) < .05:
                        events = rows
                    if abs(sum(r[1] for r in rows) - score) < .05 and abs(source['total'] - score) < .05:
                        events = rows
                        break
            players.setdefault(pid, [None] * through)[week-1] = [score, opponent, events]
    # A hover downloads only its player group. No request is needed for each week.
    groups = {}
    for pid, history in players.items():
        groups.setdefault(int(pid) % 64, {})[pid] = history
    ranks = pregame_matchups.player_ranks(players, meta or {})
    for key, group in groups.items():
        result = dict(league=manifest['league'], season=manifest['season'], through=through, players=group,
                      ranks={pid: ranks[pid] for pid in group if pid in ranks})
        (output / f'{key}.json').write_text(json.dumps(result, separators=(',', ':'), allow_nan=False), encoding='utf8')


def build(league,root,payload=None):
    out=root/'docs/bonus-games/matchups';out.mkdir(parents=True,exist_ok=True)
    payload=payload or json.loads((root/'docs/bonus-games/snapshots.json').read_text())
    season=int(payload['season']);through=int(payload['through_week']);current=min(17,through+1)
    # Bonus standings stop at 12; source publication can continue through week 17.
    source=root/('data/score_metadata.csv' if league=='ADL' else 'data/weekly_source_context.json')
    if source.exists():
        raw=next(csv.DictReader(source.open(encoding='utf-8-sig'))) if source.suffix=='.csv' else json.loads(source.read_text())
        through=max(through,int(raw.get('week',through)));current=min(17,through+1)
    collector=MatchupCollector(league,season);cal=load_calibration(league);model=load_model(league)
    meta={p['id']:p for p in many(collector.get('players','&DETAILS=1',ttl=21600).get('player'))}
    names={t['id']:t for t in payload['weeks'][str(payload['through_week'])]}
    elo={}
    with (root/'data/elo_ratings.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if int(row['season'])==season:elo[int(row['week']),row['franchise_name']]=float(row['elo'])
    expected = {}
    if league == 'ADL' and season >= 2026:
        with (root / 'data/weekly_team_metrics.csv').open(encoding='utf-8-sig') as source:
            expected = {(int(r['week']), r['franchise_id'].zfill(4)): float(r['potential_points'])
                        for r in csv.DictReader(source) if int(r['season']) == season}
    weekly_scores = {}
    weekly_details = {}
    from mfl_changes import load_news, read_events, final_details
    news = load_news(season, collector.lid)
    labels = json.loads((root/'data/mfl_stat_labels.json').read_text())

    def read_final(w):
        try:
            return final_details(read_events(season, w), news, weekly_scores[w], meta,
                                 collector.get('rules', ttl=3600), labels, season, collector.lid, w)
        except (ValueError, OSError, RuntimeError, KeyError) as error:
            print(f'::warning::Week {w} MFL events unavailable: {type(error).__name__}')
            return {}

    saved_clubs = weekly_roster_teams(root, season)
    total={};count={};manifest=dict(league=league,season=season,currentWeek=current,publishedThroughWeek=through,weeks=list(range(1,current+1)),generatedAt=dt.datetime.now(dt.timezone.utc).isoformat())
    for week in range(1,current+1):
        final=week<=through
        saved=out/f'week-{week:02}.json'
        existing=json.loads(saved.read_text(encoding='utf8')) if saved.exists() else {}
        # Never reuse a pre-correction roster or stale pregame Elo after a backfill.
        reusable = not expected or (
            existing.get('potentialSource') == 'adl-optimal-v1'
            and len(existing.get('teams', [])) == 32
            and all(t.get('optimalLineup', {}).get('points') == expected.get((week, t['id']))
                    and t.get('elo') == elo.get((week - 1, t['name']))
                    for t in existing['teams']))
        if reusable and week<through and existing.get('final') and existing.get('season')==season and existing.get('modelId')==model['id'] and existing.get('lineupSchema')==5:
            # Older published results are stable; always refresh the latest
            # completed week for Thursday corrections and the upcoming week.
            scores=collector.get('playerScores',f'&W={week}&COUNT=10000',ttl=300)
            weekly_scores[week] = {p['id']: float(p['score']) for p in many(scores.get('playerScore')) if p.get('score') not in (None, '')}
            for p in many(scores.get('playerScore')):
                if p.get('score') not in [None,'']:
                    pid=p['id'];total[pid]=total.get(pid,0)+float(p['score']);count[pid]=count.get(pid,0)+1
            if os.environ.get('REFRESH_PROCESS') == 'corrections':
                weekly_details[week] = read_final(week)
            print(league,'Weekly Matchups',week,'preserved',flush=True)
            continue
        if not final:
            live=collector.collect(requested_week=week,include_bonus=False)
            if live.get('liveProbabilityUnavailable'):raise ValueError('Current matchup probability build failed')
            previous={t['id']:t for t in payload['weeks'].get(str(min(week-1,12)),[])}
            teams=[{**t,'name':names[t['id']]['name'],'logo':names[t['id']].get('logo',''),
                'record':previous.get(t['id'],{}).get('record','0-0-0' if week==1 else '—'),
                'elo':elo.get((week-1,names[t['id']]['name'])),'scoreAdjustment':0} for t in live['teams']]
            data=dict(**manifest,lineupSchema=5,week=week,final=False,teams=teams,modelId=model['id'],
                liveProbabilityModel=live['liveProbabilityModel'],fetchedAt=live['fetchedAt'],
                estimateBasis='Current MFL starting lineups and the shared live scoring model.')
            saved.write_text(json.dumps(data,separators=(',',':'),allow_nan=False),encoding='utf8')
            print(league,'Weekly Matchups',week,len(teams),'teams (shared live collector)',flush=True)
            continue
        feed=collector.get('weeklyResults' if final else 'liveScoring',f'&W={week}'+('' if final else '&DETAILS=1'),ttl=300)
        if int(feed.get('week',-1))!=week:raise ValueError('Wrong weekly matchup feed')
        week_cal=with_start_counts(cal,collector,week,feed,final)
        clubs=franchises(feed);opponents=weekly_opponents(feed)
        if week<=12 and any(len(v)!=1 for v in opponents.values()):raise ValueError('Expected one H2H opponent for every team')
        fs=collector.get('projectedScores',f'&W={week}',ttl=300)
        if int(fs.get('week',week))!=week:raise ValueError('Wrong projection week')
        projections={p['id']:p.get('score') for p in many(fs.get('playerScore'))};available=sum(v not in [None,''] for v in projections.values())>=100
        ytd={pid:total[pid]/count[pid] for pid in count if count[pid]}
        submitted=get_submissions(collector,week)
        games=collector.game_states(week);teams=[]
        # Only earlier games contribute to fallback PPG for the next week.
        scores=collector.get('playerScores',f'&W={week}&COUNT=10000',ttl=300)
        weekly_scores[week] = {p['id']: float(p['score']) for p in many(scores.get('playerScore')) if p.get('score') not in (None, '')}
        details = read_final(week)
        if not details and existing.get('final') and existing.get('season') == season:
            details = {p['id']:p['scoringDetails'] for t in existing['teams']
                       for p in t['starters'] + t['bench'] if p.get('scoringDetails')}
        weekly_details[week] = details
        week_meta=weekly_metadata(collector,meta,week)
        if final:
            week_meta=historical_metadata(week_meta,details,week,existing if existing.get('season')==season else {})
            for pid, club in saved_clubs.get(week, {}).items():
                if pid in week_meta and not week_meta[pid].get('weeklyNFLTeam'):
                    week_meta[pid] = dict(week_meta[pid], team=club, weeklyNFLTeam=club)
        previous={t['id']:t for t in payload['weeks'].get(str(min(week-1,12)),[])}
        if final and league == 'ADL' and season >= 2026:
            from adl_optimal import apply_week
            apply_week(clubs.values(), week_meta)
        for fid,f in sorted(clubs.items()):
            players=many(f.get('player')) if final else many(f.get('players',{}).get('player'))
            starters=[];bench=[]
            for p in players:
                row=player_projection({**p,'score':p.get('score',0),'gameSecondsRemaining':0 if final else p.get('gameSecondsRemaining',3600)},week_meta,projections,games,ytd,week_cal,available)
                row['scoringDetails']=details.get(p['id'])
                if week_meta.get(p['id'],{}).get('weeklyNFLTeam'):
                    row['weeklyNFLTeam']=week_meta[p['id']]['weeklyNFLTeam']
                if row['gameStatus']=='Bye' and row['score']:
                    raise ValueError(f"Scoring player on bye in week {week}: {p['id']}")
                if final:row.update(gameStatus='Bye' if row['gameStatus']=='Bye' else 'Final',seconds=0,projectionSeconds=0,liveProjection=row['score'])
                (starters if p.get("status")=="starter" else bench).append(row)
            t=dict(id=fid,name=names[fid]['name'],logo=names[fid].get('logo',''),record=previous.get(fid,{}).get('record','0-0-0' if week==1 else '—'),elo=elo.get((week-1,names[fid]['name'])),score=float(f.get('score',0)),starters=starters,bench=bench,opponentIds=opponents[fid],lineupCount=len(starters),lineupSubmittedAt=submitted.get(fid),lineupDefaulted=fid in submitted and submitted[fid] is None)
            t['projectedScore']=t['score'] if final else sum(p['liveProjection'] for p in starters)
            t['scoreAdjustment']=round(t['score']-sum(p['score'] for p in starters),6) if final else 0
            if f.get('opt_pts') not in (None, '') and f.get('optimal'):
                t['optimalLineup'] = {'points': float(f['opt_pts']), 'ids': [pid for pid in f['optimal'].split(',') if pid]}
            teams.append(t)
        attach_probabilities(teams,model,week)
        if final:
            pre=copy.deepcopy(teams)
            for t in pre:
                t['score']=0
                for p in t['starters']:
                    bye=p.get('gameStatus')=='Bye'
                    p.update(score=0,seconds=0 if bye else 3600,projectionSeconds=0 if bye else 3600,gameStatus='Bye' if bye else 'Pregame',nflScoreboard=[])
                from live_continuous_nig import projected_points
                t['projectedScore']=sum(projected_points(p,model) for p in t['starters'])
            samples,_=attach_probabilities(pre,model,week)
            attach_postseason_probabilities(pre,samples,league,season,week)
            for t,p in zip(teams,pre):
                t['pregameProjectedScore']=p['projectedScore'];t['pregameMatchups']=p['liveMatchups']
                if 'postseasonWin' in p:t['postseasonWin']=p['postseasonWin']
        data=dict(**manifest,lineupSchema=5,week=week,final=final,teams=teams,modelId=model['id'],estimateBasis='Rebuilt pregame estimates use the current calibration and historical submitted starters; these are not archived pregame forecasts.' if final else 'Current MFL starting lineups and the shared live scoring model.',fetchedAt=dt.datetime.now(dt.timezone.utc).isoformat())
        if final and expected:
            for team in teams:
                if abs(team['optimalLineup']['points'] - expected[week, team['id']]) > 1e-6:
                    raise ValueError(f"ADL Week {week} {team['id']} potential differs from weekly source")
            data['potentialSource'] = 'adl-optimal-v1'
        (out/f'week-{week:02}.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False),encoding='utf8')
        for p in many(scores.get('playerScore')):
            if p.get('score') not in [None,'']:
                pid=p['id'];total[pid]=total.get(pid,0)+float(p['score']);count[pid]=count.get(pid,0)+1
        print(league,'Weekly Matchups',week,len(teams),'teams',flush=True)
    if expected:
        update_optimal_archive(out, through, season)
    write_postseason_scoring(league, root, out, season, through)
    for w, events in weekly_details.items():
        if w <= through:
            if not events:
                print(f'::warning::Week {w} MFL raw events unavailable')
                continue
            weekly_details[w] = refresh_final_details(out/f'week-{w:02}.json', events, weekly_scores[w], w)
    write_player_history(out, manifest, weekly_scores, root, weekly_details, meta)
    pregame_matchups.publish(out, manifest)
    (out/'index.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--league',required=True);p.add_argument('--root',type=Path,default=Path('.'));a=p.parse_args();build(a.league,a.root)
