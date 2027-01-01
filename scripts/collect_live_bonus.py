if __package__:
    from .mfl_budget import guarded_open, CoordinationError
else:
    from mfl_budget import guarded_open, CoordinationError
from football_season import current_season
import math
from player_availability import status_code, unavailable_status, remaining_exposure, weekly_metadata, historical_metadata
"""Public MFL live-score relay; separate data branch, no forecast/result writes."""
import argparse,base64,datetime as dt,gzip,hashlib,json,os,time,urllib.request,urllib.error
import ssl
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead, RemoteDisconnected
from lineup_submissions import get_submissions
from nfl_live_calendar import active as calendar_active
from pathlib import Path
from fs_pregame_calibration import calibrated_projection,load_calibration,model_a_week,candidate_b_fit
from pooled_start_counts import with_start_counts
from live_unit_status import annotate_player,unit_summary,DEFINITION as UNIT_ON_FIELD_DEFINITION
IDS={f'{i:04}' for i in range(1,33)}
BRANCH='live-bonus-watch'


class MFLReadExhausted(RuntimeError):
    pass


def transient_public_read(error):
    if isinstance(error,urllib.error.HTTPError):
        return error.code in (408,429,500,502,503,504)
    if isinstance(error,urllib.error.URLError):
        return not isinstance(error.reason,ssl.SSLCertVerificationError)
    return isinstance(error,(TimeoutError,ConnectionError,IncompleteRead,RemoteDisconnected,json.JSONDecodeError))


def public_read_delay(error,attempt):
    if not isinstance(error,urllib.error.HTTPError) or error.code!=429:
        return 2**attempt
    retry_after=error.headers.get('Retry-After') if error.headers else None
    if retry_after:
        try:
            return max(1,int(retry_after))
        except ValueError:
            try:
                return max(1, math.ceil((parsedate_to_datetime(retry_after)-dt.datetime.now(dt.timezone.utc)).total_seconds()))
            except (ValueError,TypeError,OverflowError):
                pass
    return 4*(2**attempt)


def many(x):return [] if x is None else x if isinstance(x,list) else [x]
def window(now):
    return calendar_active(now, current_season())


def near_window(now):
    return calendar_active(now, current_season(), lead_minutes=65)


def correction_next_week(receipt,league,season,expected_week=None,source_run=None):
    valid=(receipt.get('season')==season and receipt.get('league_id')=={'ADL':'60206','FAFL':'22686'}[league]
           and receipt.get('status')=='success' and receipt.get('process')=='corrections'
           and receipt.get('bonus_mfl_verified') is True and receipt.get('payouts_verified') is True
           and isinstance(receipt.get('week'),int) and 1<=receipt['week']<=17)
    if expected_week is not None:
        if not valid or receipt['week']!=expected_week or str(receipt.get('run_id'))!=str(source_run):
            raise ValueError('Rollover requires this successful official correction run receipt')
    return min(receipt['week']+1,18) if valid else 1

def published_postseason_week(root, league, season):
    path = root / 'docs/bonus-games/matchups/index.json'
    if not path.exists():
        return 1
    manifest = json.loads(path.read_text(encoding='utf-8'))
    week = manifest.get('currentWeek')
    if (manifest.get('league'), manifest.get('season')) != (league, season):
        return 1
    if (isinstance(week, int) and 13 <= week <= 17
            and manifest.get('publishedThroughWeek') == week - 1
            and week in manifest.get('weeks', [])):
        return week
    return 1


def snapshot_advances(current,incoming):
    if not current:return True
    if current.get('league')!=incoming['league']:raise ValueError('Wrong league in live branch state')
    old=(int(current['season']),int(current['week']))
    new=(int(incoming['season']),int(incoming['week']))
    if old[0]==new[0]:
        old_correction=(current.get('officialCorrectionWeek',0),current.get('officialCorrectionAt',''))
        new_correction=(incoming.get('officialCorrectionWeek',0),incoming.get('officialCorrectionAt',''))
        if new_correction<old_correction:return False
    if new!=old:return new>old
    if current.get('complete') and not incoming.get('complete'):return False
    return dt.datetime.fromisoformat(incoming['fetchedAt'].replace('Z','+00:00'))>=dt.datetime.fromisoformat(current['fetchedAt'].replace('Z','+00:00'))
def franchises(node):
    result={}
    for match in many(node.get('matchup')):
        for f in many(match.get('franchise')):
            if f['id'] == 'BYE':
                continue
            fid=str(f['id']).zfill(4)
            if fid in result and float(result[fid]['score'])!=float(f['score']):raise ValueError('Conflicting franchise scores')
            result[fid]=f
    for f in many(node.get('franchise')):result[str(f['id']).zfill(4)]=f
    if set(result)!=IDS:raise ValueError('Live scoring must contain all 32 teams')
    return result

def weekly_opponents(node):
    result={fid:set() for fid in IDS}
    for matchup in many(node.get('matchup')):
        ids={str(f.get('id','')).zfill(4) for f in many(matchup.get('franchise'))}&IDS
        if len(ids)==2:
            for fid in ids:result[fid].update(ids-{fid})
    return {fid:sorted(opponents) for fid,opponents in result.items()}
def number(v):
    f=float(v)
    if not (-100000<f<100000):raise ValueError('Invalid score')
    return f

def nfl_scoreboard(competition,aliases):
    """Away/home NFL scores, with possession only when explicitly reported live."""
    teams=many(competition.get('competitors'))
    if len(teams)!=2:return []
    status=competition.get('status',{});kind=status.get('type',{})
    possession=str((competition.get('situation') or {}).get('possession') or '')
    active=kind.get('state')=='in' and not kind.get('completed') and kind.get('name')!='STATUS_HALFTIME' and float(status.get('clock',0))>0
    result=[]
    for t in sorted(teams,key=lambda t:0 if t.get('homeAway')=='away' else 1):
        raw=t.get('score');abbr=t.get('team',{}).get('abbreviation','')
        if raw in [None,''] or not abbr:return []
        try:score=float(raw)
        except (TypeError,ValueError):return []
        if not math.isfinite(score) or score<0 or not score.is_integer():return []
        team=aliases.get(abbr,abbr)
        has_ball=active and bool(possession) and (possession==str(t.get('id',t.get('team',{}).get('id',''))) or aliases.get(possession,possession)==team)
        result.append(dict(team=team,score=int(score),possession=has_ball))
    return result


def valid_espn_clock(game):
    period, clock = game.get('period'), game.get('clock')
    return (game.get('state') == 'in' and not game.get('completed')
            and type(period) is int and 1 <= period <= 5
            and type(clock) in (int, float) and 0 <= clock <= (600 if period == 5 else 900))


def game_clock(seconds,game=None):
    game=game or {};seconds=max(0,min(3600,int(seconds)))
    period=game.get('period') or 0;state=game.get('state','')
    scores=game.get('scores',[])
    known=len(scores)==2 and all(x is not None for x in scores)
    # A confirmed final may retain time on a walk-off OT clock. Final OT ties are legal.
    if game.get('completed') and state=='post' and known and (scores[0]!=scores[1] or period>4):return 0,'Final'
    if valid_espn_clock(game) and period==5:
        remaining=max(0,int(float(game['clock'])))
        if remaining==0:return 0,'Awaiting final status'
        return remaining,'OT '+str(remaining//60)+':'+str(remaining%60).zfill(2)
    # All players in a verified NFL game share one clock, even when MFL still reports mid-quarter time.
    if valid_espn_clock(game):
        quarter_clock=int(game['clock'])
        remaining=(4-period)*900+quarter_clock
        if game.get('halftime'):return remaining,'Halftime'
        if remaining:return remaining,f'{period}Q {quarter_clock//60}:{quarter_clock%60:02d}'
        return 0,('Awaiting OT' if known and scores[0]==scores[1] else 'Awaiting final status')
    if seconds==0:
        return 0,('Awaiting OT' if period==4 and known and scores[0]==scores[1] else 'Awaiting final status')
    if seconds==3600:return seconds,('1Q 15:00' if state=='in' else 'Pregame')
    if game.get('halftime'):return seconds,'Halftime'
    quarter=4-(seconds-1)//900;clock=seconds-(4-quarter)*900
    return seconds,str(quarter)+'Q '+str(clock//60)+':'+str(clock%60).zfill(2)

def record_clock_observation(diagnostics, player, raw_seconds, game):
    """Count identical starter clocks without adding player identifiers to the archive."""
    nfl_game = player.get('nflGame') or player.get('nflTeam') or 'unknown'
    entry = diagnostics['games'].setdefault(nfl_game, dict(
        kickoff=player.get('kickoff'), nflCheckedAt=game.get('scoreboardCheckedAt'),
        nflState=game.get('state'), nflCompleted=game.get('completed'), nflPeriod=game.get('period'), nflClock=game.get('clock'),
        observations={}))
    raw = None if raw_seconds is None else int(raw_seconds)
    chosen = (player['seconds'], player['gameStatus'])
    if player['gameStatus']=='Bye':
        source='MFL schedule'
    elif valid_espn_clock(game):
        source='ESPN clock'
    elif chosen != game_clock(raw or 0) and game.get('state'):
        source='NFL scoreboard'
    elif raw is not None:
        source='MFL clock'
    else:
        source='Unverified'
    key=f'MFL {raw} → {chosen[0]} {chosen[1]} ({source})'
    entry['observations'][key] = entry['observations'].get(key, 0)+1


def starter_progress(starters):
    live=sum(p['gameStatus'] not in ['Pregame','Final','Bye'] for p in starters)
    yet=sum(p['seconds']>0 and p['gameStatus']=='Pregame' for p in starters)
    return dict(playing=live,yet=yet,seconds=sum(p['seconds'] for p in starters))

def injury_code(value):
    return status_code(value)

def current_player_score(player,details,now=None):
    """Prefer fresh timestamped event totals; never choose a score by magnitude."""
    fallback=number(player.get('score',0))
    if not details:return fallback,'MFL liveScoring',None
    try:
        stamp=dt.datetime.fromisoformat(details['sourceUpdatedAt'].replace('Z','+00:00'))
        age=((now or dt.datetime.now(dt.timezone.utc))-stamp).total_seconds()
        total=float(details['total']);parts=[float(row['points']) for row in details['rows']]
        if not -30<=age<=120 or not math.isfinite(total) or any(not math.isfinite(v) for v in parts) or abs(sum(parts)-total)>.05:
            return fallback,'MFL liveScoring',None
        return total,'MFL live raw stats',details['sourceUpdatedAt']
    except (KeyError,TypeError,ValueError,OverflowError):return fallback,'MFL liveScoring',None

def player_projection(player,metadata,projections,games=None,ytd_ppg=None,calibration=None,fs_feed_available=True):
    pid=player['id'];meta=metadata.get(pid,{})
    score=number(player.get('score',0));seconds=max(0,min(3600,int(player.get('gameSecondsRemaining',0))))
    game=(games or {}).get(meta.get('team'),{})
    seconds,game_status=game_clock(seconds,game)
    from nfl_teams import MFL_TEAMS
    # Unknown players and free agents have no scheduled club to check.
    if games and meta.get('team') in MFL_TEAMS and meta['team'] not in games and not score:
        seconds,game_status=0,'Bye'
    raw=projections.get(pid);pregame=None if raw in [None,''] else number(raw)
    source='Fantasy Sharks' if pregame is not None else 'Unavailable'
    if pregame is None and (ytd_ppg or {}).get(pid) not in [None,'']:
        pregame=number(ytd_ppg[pid]);source='YTD PPG'
    # MFL omits players without a Sharks projection. Use league YTD PPG next;
    # zero additional points applies only when neither source is available.
    # Reserve the regular-season OT period while its start is pending. The
    # displayed clock remains zero; this is an explicit provisional exposure.
    blocked=game_status=='Bye' or unavailable_status(meta.get('injuryStatus'))
    projection_seconds=0 if blocked else (600 if game_status.startswith('Awaiting') else seconds)
    submitted_starter=str(player.get('status','starter')).lower()=='starter'
    start_counts=(calibration or {}).get('_startCounts',{}).get(pid,{'ADL':0,'FAFL':0}) if '_startCounts' in (calibration or {}) else None
    calibrated=0. if blocked else calibrated_projection(pregame,meta.get('position',''),source,calibration,fs_feed_available,submitted_starter,start_counts,player_id=pid)
    calibration_key=('positions' if submitted_starter else 'fsBenchPositions') if source=='Fantasy Sharks' else ('ytdPositions' if submitted_starter else 'ytdRosteredPositions') if fs_feed_available else 'ytdGeneralPositions'
    if source=='Fantasy Sharks' and (calibration or {}).get('unifiedFSPositions'):calibration_key='unifiedFSPositions'
    if source=='YTD PPG' and (calibration or {}).get('unifiedYTDPositions'):calibration_key='unifiedYTDPositions' if fs_feed_available else 'unifiedYTDGeneralPositions'
    applied=bool(pregame is not None and source in ('Fantasy Sharks','YTD PPG') and calibration and meta.get('position','') in calibration.get(calibration_key,{}))
    if blocked:
        pregame=calibrated=0.;source='Unavailable — '+('Bye' if game_status=='Bye' else injury_code(meta.get('injuryStatus')));applied=False
    projected=score+projection_seconds/3600*(calibrated if calibrated is not None else 0)
    result=dict(id=pid,name=meta.get('name',pid),position=meta.get('position',''),nflTeam=meta.get('team',''),injuryStatus=injury_code(meta.get('injuryStatus')),injuryDetails=meta.get('injuryDetails',''),score=score,seconds=seconds,projectionSeconds=projection_seconds,gameStatus=game_status,kickoff=game.get('kickoff'),nflGame=game.get('nflGame'),gameSide=game.get('gameSide',1),nflScoreboard=game.get('scoreboard',[]),pregameProjection=pregame,calibratedPregameProjection=calibrated,pregameCalibrationId=calibration.get('id') if applied else None,fsProjectionFeedAvailable=fs_feed_available,projectionSource=source,liveProjection=round(projected,6))
    if applied and candidate_b_fit(calibration, source, result['position'], pid):
        result['pregameCalibrationId'] = 'Candidate-B-2026-v1'
    if applied and model_a_week(calibration, source, result['position'], pid, fs_feed_available, submitted_starter):
        result['pregameCalibrationId'] = 'Model-A-2026-v1'
    if start_counts is not None:result.update(pooledStarts=start_counts,pooledStartsContext=calibration.get('_startCountsContext'))
    model=(calibration or {}).get('conditionalLiveModel')
    if model and model.get('shape')=='ContinuousNIG':
        from live_continuous_nig import projected_points
        result['liveProjection']=round(projected_points(result,model),6)
        result['liveProjectionModel']=model['id']
    return annotate_player(result,game)
def legal_potential(candidates,rules,decimals=1):
    limits={}
    for p in many(rules['position']):
        lohi=list(map(int,p['limit'].split('-')));pos=p['name'];limits[pos]=(lohi[0],lohi[-1],'off' if pos in ['QB','RB','WR','TE'] else 'st' if pos in ['PK','PN'] else 'def')
    totals={'off':int(rules.get('iop_starters',7)),'def':int(rules['idp_starters'])};totals['st']=int(rules['count'])-sum(totals.values());total=0.
    for group,count in totals.items():
        states={0:(0,0.)}
        for pos,(lo,hi,g) in limits.items():
            if g!=group:continue
            values=sorted([value for p,value in candidates if p==pos],reverse=True);prefix=[0.]
            for v in values:prefix.append(prefix[-1]+v)
            new={}
            for used,(real,score) in states.items():
                for n in range(min(hi,len(values),count-used)+1):
                    for vacancy in range(max(0,lo-n),min(hi-n,count-used-n)+1):
                        key=used+n+vacancy;value=(real+n,score+prefix[n])
                        if key not in new or value>new[key]:new[key]=value
            states=new
        if count not in states:raise ValueError('Invalid lineup constraints')
        total+=states[count][1]
    return round(total,decimals)

LOCK_FIELDS = ('pregameProjection','calibratedPregameProjection','projectionSource',
               'pregameCalibrationId','fsProjectionFeedAvailable','pooledStarts',
               'pooledStartsContext','injuryStatus','injuryDetails')


def prior_lineups(snapshot, league, season, week):
    if not snapshot or (snapshot.get('league'),snapshot.get('season'),snapshot.get('week')) != (league,season,week):
        return {}
    return {(t['id'], p['id']):(group == 'starters',p) for t in snapshot['teams']
            for group in ('starters','bench') for p in t.get(group,[])}


def locked_week(games, prior, result):
    # Require confirmed starts for every scheduled game, including games without starters.
    if not games or not prior or not all(g.get('state') == 'in' or
            (g.get('state') == 'post' and g.get('completed')) for g in games.values()):
        return False
    for fid, club in result.items():
        for row in many(club.get('players',{}).get('player')):
            entry = prior.get((fid,row['id']))
            if not entry:
                if str(row.get('status','')).lower() == 'starter':
                    return False
                continue
            p = entry[1]
            if 'rosterStatus' not in p or p.get('gameStatus') == 'Pregame':
                return False
            if p.get('nflGame') and (not p.get('kickoffLocked') or
                    games.get(p['nflTeam'],{}).get('kickoff') != p.get('kickoff')):
                return False
    return True


def verified_starters(rows, club):
    # A substitution applies to the whole franchise, even across kickoff locks.
    ids = {r['id'] for r in rows if str(r.get('status','')).lower() == 'starter'}
    if (not ids or len({r['id'] for r in rows}) != len(rows) or
            any(str(r.get('status','')).lower() not in ('starter','nonstarter') for r in rows) or
            not abs(sum(float(r['score']) for r in rows if r['id'] in ids)-float(club['score'])) < .051):
        raise ValueError('Incomplete or inconsistent MFL lineup')
    return ids


def preserve_projection(projected, status, starter, prior, games, model):
    game = games.get(projected.get('nflTeam'),{})
    started = game.get('state') == 'in' or (game.get('state') == 'post' and game.get('completed'))
    if not started and not game.get('state'):
        started = projected['gameStatus'] not in ('Pregame','Bye') and bool(game.get('kickoff')) and game['kickoff'] <= time.time()
    projected['rosterStatus'] = status
    if not started:
        return
    projected['kickoffLocked'] = True
    if not prior:
        return
    was_starter, old = prior
    if old.get('nflGame') != projected.get('nflGame') or old.get('kickoff') != projected.get('kickoff'):
        return
    if not old.get('kickoffLocked') and (was_starter != starter or old.get('gameStatus') != 'Pregame'):
        return
    if not old.get('kickoffLocked') and old.get('projectionSource') == 'Unavailable' and projected.get('pregameProjection') is not None:
        return
    for field in LOCK_FIELDS:
        if field in old:
            projected[field] = old[field]
    projected['projectionSeconds'] = (0 if unavailable_status(projected.get('injuryStatus'))
        else 600 if projected['gameStatus'].startswith('Awaiting') else projected['seconds'])
    if model and model.get('shape') == 'ContinuousNIG':
        from live_continuous_nig import projected_points
        projected['liveProjection'] = round(projected_points(projected,model),6)
    else:
        projected['liveProjection'] = round(projected['score']+projected['projectionSeconds']/3600*
                                             (projected.get('calibratedPregameProjection') or 0),6)
    return


class Collector:
    read_timeouts=(8,12,25)
    request_spacing=0
    max_retry_delay=15

    def __init__(self,league,season=None,minimum_week=1):self.league=league;self.season=current_season() if season is None else season;self.lid={'ADL':'60206','FAFL':'22686'}[league];self.cache={};self.minimum_week=minimum_week
    def get(self,kind,extra='',ttl=0):
        key=kind,extra;now=time.time()
        if key in self.cache and now-self.cache[key][0]<ttl:return self.cache[key][1]
        url=f'https://api.myfantasyleague.com/{self.season}/export?TYPE={kind}&JSON=1'+('' if kind in ['nflSchedule','injuries'] else '&L='+self.lid)+extra
        if not ttl:url+='&_='+str(int(now//60))
        req=urllib.request.Request(url,headers={'User-Agent':'GM-Dashboard-Live-Bonus-Watch/1.0'})
        if time.monotonic() < getattr(self, '_mfl_resume_at', 0):
            raise MFLReadExhausted('MFL rate limit cooldown: '+kind)
        rate_limit_seen = False
        if self.request_spacing:time.sleep(self.request_spacing)
        for attempt,timeout in enumerate(self.read_timeouts):
            try:
                if attempt == 0 and kind == 'players' and extra == '&DETAILS=1' and ttl > 0:
                    timeout = getattr(self, 'directory_timeout', timeout)
                with guarded_open(urllib.request.urlopen, req,timeout=timeout) as response:data=json.load(response)
                break
            except (OSError,IncompleteRead,json.JSONDecodeError) as error:
                if not transient_public_read(error):raise
                delay=max(self.request_spacing,public_read_delay(error,attempt))
                if getattr(error, 'code', None) == 429:
                    rate_limit_seen = True
                    self._mfl_resume_at = max(getattr(self, '_mfl_resume_at', 0),
                                              time.monotonic() + delay)
                if attempt==len(self.read_timeouts)-1 or delay>self.max_retry_delay:
                    raise MFLReadExhausted('MFL public read retry exhausted: '+kind) from error
                if (not rate_limit_seen and kind == 'weeklyResults' and self.league == 'ADL' and attempt == len(self.read_timeouts)-2
                        and getattr(error, 'code', None) != 429):
                    alternate = url.replace('https://api.myfantasyleague.com/', 'https://www46.myfantasyleague.com/', 1)
                    req = urllib.request.Request(alternate, headers=req.headers)
                    print('Retrying public ADL weekly results on the league server.', flush=True)
                # Spend one existing retry on the league server. Never swap
                # hosts after a rate limit or substitute cached live scores.
                if (not rate_limit_seen and self.season == 2026 and attempt == 0
                        and kind in ('liveScoring', 'players', 'league', 'rosters',
                                     'projectedScores', 'playerScores', 'rules')
                        and len(self.read_timeouts) > 1):
                    host = {'ADL': 'www46', 'FAFL': 'www43'}[self.league]
                    alternate = url.replace('https://api.myfantasyleague.com/',
                                            f'https://{host}.myfantasyleague.com/', 1)
                    req = urllib.request.Request(alternate, headers=req.headers)
                elif attempt == 1 and kind != 'weeklyResults' and not rate_limit_seen:
                    req = urllib.request.Request(url, headers=req.headers)
                print('Retrying public MFL read:',kind,'attempt',attempt+2,flush=True)
                time.sleep(delay)
        if not isinstance(data,dict) or data.get('error') or not isinstance(data.get(kind),dict):
            raise ValueError('MFL '+kind+' unavailable')
        self.cache[key]=(time.time(),data[kind]);return data[kind]
    def scoring_details(self,week,players):
        from mfl_stat_details import fetch_raw_details, details_from_raw
        key=('scoring-details',week,tuple(sorted(players.items())));now=time.time()
        if key in self.cache and now-self.cache[key][0]<50:return self.cache[key][1]
        try:
            rules=self.get('rules',ttl=3600);labels=json.loads((__import__('pathlib').Path(__file__).resolve().parents[1]/'data/mfl_stat_labels.json').read_text())
            shared=getattr(self,'nfl_inputs',{}).get('raw')
            data=(details_from_raw(shared,rules,players,self.season,self.lid,week,labels) if shared
                  else fetch_raw_details(self.season,self.lid,week,players,rules,labels))
            self.cache[key]=(now,data);return data
        except Exception as error:
            print('Player scoring details unavailable; retaining last known details:',type(error).__name__,flush=True)
            return self.cache.get(key,(0,{}))[1]
    def restore_finals(self, week, games):
        """Retain verified results only. An expired live clock must never be replayed."""
        finals = self.cache.setdefault(('confirmed-finals', self.season, week), (0, {}))[1]
        path = Path(__file__).resolve().parents[1]/'docs'/'nfl-confirmed-finals'/f'{self.season}-{week}.json'
        if path.is_file():
            try:
                report = json.loads(path.read_text())
                if (report['season'], report['week']) == (self.season, week):
                    for row in report['games']:
                        board = row['scoreboard']
                        if len(board) != 2 or '|'.join(sorted(x['team'] for x in board)) != row['game']:
                            continue
                        scores = [x['score'] for x in board]
                        if not all(isinstance(x, int) and x >= 0 for x in scores):
                            continue
                        info = dict(kickoff=int(row['kickoff']), scores=scores, scoreboard=board,
                                    completed=True, state='post', period=int(row.get('period', 4)), clock=0)
                        if game_clock(0, info)[1] == 'Final':
                            finals.setdefault(row['game'], info)
            except (OSError, KeyError, ValueError, TypeError):
                print('Invalid NFL final record', flush=True)
        for game in games.values():
            key = game['nflGame']
            if game.get('scoreboard') and game_clock(0, game)[1] == 'Final':
                finals[key] = {k:v for k,v in game.items() if k not in ('gameSide','nflGame')}
            elif key in finals and abs(game['kickoff']-finals[key]['kickoff']) <= 3600:
                game.update(finals[key], kickoff=game['kickoff'])
        return games

    def game_states(self,week):
        # MFL exposes total game seconds but no explicit quarter/OT flag. The
        # public NFL scoreboard supplies that metadata for the same NFL games.
        games={}
        try:
            schedule=self.get('nflSchedule','&W='+str(week))
            matches=many(schedule.get('matchup'))
            for m in matches:
                ids=sorted(t['id'] for t in many(m.get('team')))
                for tid in ids:games[tid]=dict(kickoff=int(m['kickoff']),nflGame='|'.join(ids),gameSide=1 if tid==ids[0] else -1)
            key=('nfl-game-states',week);now=time.time()
            if not getattr(self,'nfl_inputs',{}).get('events') and key in self.cache and now-self.cache[key][0]<45:return self.cache[key][1]
            url='https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates='+str(self.season)+'&week='+str(week)+'&seasontype=2'
            def events_for(endpoint, timeout):
                request = urllib.request.Request(endpoint, headers={'User-Agent':'GM-Dashboard-Live-Bonus-Watch/1.0'})
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read()
                if raw.startswith(b'\x1f\x8b'):
                    raw = gzip.decompress(raw)
                return json.loads(raw)['events']

            try:
                events = getattr(self,'nfl_inputs',{}).get('events') or events_for(url, 8)
            except (OSError, ValueError, KeyError, IncompleteRead):
                events = []
            # A missing weekly feed must not imply OT for a game from another day.
            # The zero clock selects dates to check, never establishes a final.
            if not events:
                from zoneinfo import ZoneInfo
                eastern = ZoneInfo('America/New_York')
                dates = {dt.datetime.fromtimestamp(int(m['kickoff']), eastern).strftime('%Y%m%d')
                         for m in matches if str(m.get('gameSecondsRemaining')) == '0'}
                for day in sorted(dates, reverse=True):
                    try:
                        events.extend(events_for(url.split('?')[0]+'?dates='+day, 3))
                    except (OSError, ValueError, KeyError, IncompleteRead):
                        continue
            scoreboard_checked_at=dt.datetime.now(dt.timezone.utc).isoformat()
            from nfl_teams import TEAM_ALIASES
            aliases=TEAM_ALIASES
            for event in events:
                if int(event.get('season',{}).get('year',0))!=self.season:continue
                if int(event.get('week',{}).get('number',week))!=week:continue
                for competition in event.get('competitions',[]):
                    ids=[aliases.get(t['team']['abbreviation'],t['team']['abbreviation']) for t in competition.get('competitors',[])]
                    matching=next((m for m in matches if set(ids)=={t['id'] for t in many(m.get('team'))}),None)
                    if matching is None:continue
                    kickoff=dt.datetime.fromisoformat(competition['date'].replace('Z','+00:00')).timestamp()
                    if abs(kickoff-int(matching['kickoff']))>3600:continue
                    status=competition.get('status',event.get('status',{}));kind=status.get('type',{})
                    try:
                        period = int(status.get('period',0))
                        clock = float(status.get('clock',-1))
                    except (ValueError, TypeError, OverflowError):
                        continue
                    if not math.isfinite(clock):clock=-1
                    info=dict(period=period,clock=clock,state=kind.get('state',''),completed=kind.get('completed') is True,scores=[float(t['score']) if t.get('score') not in [None,''] else None for t in competition.get('competitors',[])],halftime=kind.get('name')=='STATUS_HALFTIME',kickoff=int(matching['kickoff']))
                    info['scoreboard']=nfl_scoreboard(competition,aliases)
                    info['scoreboardCheckedAt']=scoreboard_checked_at
                    for tid in ids:games[tid]={**games.get(tid,{}),**info}
            self.restore_finals(week, games)
            if events:self.cache[key]=(now,games)
            return games
        except Exception as error:
            print('NFL period metadata unavailable; retaining MFL game clocks:',type(error).__name__,flush=True)
            return self.restore_finals(week, games)
    @staticmethod
    def public_starters(rules):
        import re
        positions = [{'name':p['name'], 'limit':p['limit']} for p in rules['position']]
        if (len(positions) != 11 or {p['name'] for p in positions} != set('QB RB WR TE PK PN DT DE LB CB S'.split())
                or any(not re.fullmatch(r'[0-9](?:-[0-9])?', p['limit']) for p in positions)):
            raise ValueError('Invalid starter positions')
        totals = {key:rules[key] for key in ('count','idp_starters','iop_starters') if key in rules}
        if tuple(map(int,(totals['count'], totals['idp_starters'], totals.get('iop_starters',7)))) != (21,12,7):
            raise ValueError('Unsupported starter totals')
        result = dict(totals, position=positions)
        legal_potential([], result)
        return result

    def starter_cache(self):
        # Publish only the public limits, never the league export. A fallback
        # cannot renew the original MFL timestamp or seed a later week.
        if getattr(self,'_fallback_limits',None):
            return self._fallback_limits
        try:
            at, league = self.cache['league','']
            return dict(at=at, starters=self.public_starters(league['starters']))
        except (ValueError, KeyError, TypeError, OverflowError):
            return None

    def starter_rules(self, week):
        from mfl_budget import CoordinationError
        self._fallback_limits = None
        try:
            return self.get('league',ttl=3600)['starters']
        except (CoordinationError, MFLReadExhausted) as error:
            if not getattr(self,'use_history',False) or getattr(self,'_mfl_resume_at',None) is not None:
                raise
            if isinstance(error, CoordinationError):
                if str(error) not in ('MFL coordinator unavailable; request withheld',
                                      'MFL permit deadline exceeded; request withheld'):
                    raise
            elif not transient_public_read(error.__cause__) or getattr(error.__cause__,'code',None) == 429:
                raise
            try:
                url = f'https://raw.githubusercontent.com/TheMathNinja/{self.league}-GM-Dashboard/{BRANCH}/watch-state.json'
                with urllib.request.urlopen(url, timeout=5) as response:
                    marker = json.loads(response.read(16384))
                entry = marker['starterCache']
                if ((marker['league'],marker['season'],marker['week']) == (self.league,self.season,week)
                        and 0 <= time.time()-entry['at'] < 6*3600):
                    rules = self.public_starters(entry['starters'])
                    self._fallback_limits = dict(at=entry['at'], starters=rules)
                    print('Reusing same-week starter limits after league read outage.',flush=True)
                    return rules
            except (OSError, IncompleteRead, ValueError, KeyError, TypeError, OverflowError):
                pass
            raise

    def player_directory(self, result, cached):
        # Only verified_history for this exact publication can supply metadata.
        # Live scores, injuries and lineups must still come from their own feeds.
        try:
            players=self.get('players','&DETAILS=1',ttl=21600)
            return {p['id']:p for p in many(players.get('player'))}
        except (OSError,MFLReadExhausted,CoordinationError) as error:
            if isinstance(error, CoordinationError) and str(error) != 'Public reference deferred':
                raise
            if not cached:raise
            metadata=cached[2]
            if any(row['id'] not in metadata for team in result.values()
                   for row in many(team.get('players',{}).get('player'))):raise
            print('Using verified same-week player directory',flush=True)
            return metadata

    def verified_history(self,week):
        """Use only a complete cache for this exact publication and correction."""
        key=('history',self.season,week)
        if key in self.cache:return self.cache[key][1]
        root=Path(__file__).resolve().parents[1]
        try:
            with gzip.open(root/'data/forecast-seed.json.gz','rt') as file:
                seed=json.load(file)
            if (seed['league'],seed['season'],seed['week'])!=(self.league,self.season,week):return None
            if seed['historyVersion']!=getattr(self,'version',(None,None,seed['historyVersion']))[2]:return None
            manifest=json.loads((root/'docs/bonus-games/matchups/index.json').read_text())
            if seed['historyVersion']!=manifest['generatedAt'] or manifest['currentWeek']!=week:return None
            receipt=root/'data/refresh_receipts/corrections.json'
            if receipt.exists() and json.loads(receipt.read_text()).get('completed_at')!=seed['officialCorrectionAt']:return None
            previous=seed['completed']
            if [w['week'] for w in previous]!=list(range(1,week)):return None
            if any({t['id'] for t in w['teams']}!=IDS or len(w['teams'])!=32 for w in previous):return None
            history=seed['priorYtd']
            if not history or not all(math.isfinite(v) for v in history.values()):return None
            directory={p['id']:dict(id=p['id'],name=p['name'],team=p['nflTeam'],position=p['position'])
                       for t in seed['teams'] for p in t['starters']+t['bench']}
            self.cache[key]=(time.time(),(previous,history,directory))
            return previous,history,directory
        except (OSError,EOFError,ValueError,TypeError,KeyError):
            return None

    def prior_ytd_ppg(self,week):
        # Never include a partially played forecast week in the fallback.
        total={};count={}
        for w in range(1,week):
            scores=self.get('playerScores',f'&W={w}&COUNT=10000',ttl=1200)
            for p in many(scores.get('playerScore')):
                if p.get('score') not in [None,'']:
                    pid=p['id'];total[pid]=total.get(pid,0)+float(p['score']);count[pid]=count.get(pid,0)+1
        return {pid:total[pid]/count[pid] for pid in count}

    def collect(self,requested_week=None,include_bonus=True,postseason_context=None):
        live=self.get('liveScoring','&DETAILS=1'+(f'&W={requested_week}' if requested_week else ''));sourceweek=int(live['week'])
        if requested_week is not None and sourceweek!=requested_week:raise ValueError('Wrong requested live week')
        if sourceweek<self.minimum_week:
            if self.minimum_week<=17:
                live=self.get('liveScoring','&DETAILS=1&W='+str(self.minimum_week))
                if int(live['week'])!=self.minimum_week:raise ValueError('MFL did not return the requested upcoming week')
            sourceweek=self.minimum_week
        week=min(sourceweek,17)
        if not 1<=week<=17:raise ValueError('No supported live week')
        if sourceweek>17:live=self.get('liveScoring','&DETAILS=1&W=17')
        clock_diagnostics=dict(clockPolicy='ESPN-first-v1',mflCheckedAt=dt.datetime.now(dt.timezone.utc).isoformat(),games={})
        cached=self.verified_history(week) if getattr(self,'use_history',False) else None
        previous=cached[0] if cached else []
        for w in range(len(previous)+1,week):
            feed=self.get('weeklyResults','&W='+str(w),ttl=1200)
            if int(feed.get('week',-1))!=w:raise ValueError('Completed score feed returned the wrong week')
            if self.league == 'ADL' and self.season >= 2026:
                from adl_optimal import apply_week
                prior_players = self.get('players','&DETAILS=1',ttl=21600)
                apply_week(franchises(feed).values(), {p['id']: p for p in many(prior_players['player'])})
            result=franchises(feed);previous.append(dict(week=w,teams=[dict(id=fid,score=number(f['score']),potential=number(f['opt_pts']) if f.get('opt_pts') not in [None,''] else None) for fid,f in sorted(result.items())]))
        details={}
        result=franchises(live);opponents=weekly_opponents(live);rules=self.starter_rules(week)
        metadata=self.player_directory(result,cached)
        positions={pid:p['position'] for pid,p in metadata.items()}
        teams=[]
        games=self.game_states(week)
        base=getattr(self,'kickoff_snapshot',None)
        prior=prior_lineups(base,self.league,self.season,week)
        closed=locked_week(games,prior,result)
        if closed:
            status={key:entry[1]['rosterStatus'] for key,entry in prior.items()}
            fs={}
            submitted={t['id']:t['lineupSubmittedAt'] for t in base['teams']
                       if t.get('lineupSubmittedAt') or t.get('lineupDefaulted')}
        else:
            rosters=self.get('rosters',ttl=300)
            status={(f['id'],p['id']):str(p.get('status','ROSTER')).upper()
                    for f in many(rosters.get('franchise')) for p in many(f.get('player'))}
            fs=self.get('projectedScores','&W='+str(week),ttl=900)
            submitted=get_submissions(self,week)
        if int(fs.get('week',week))!=week:raise ValueError('Wrong projection week')
        projections={p['id']:p.get('score') for p in many(fs.get('playerScore'))}
        fs_feed_available=sum(value not in [None,''] for value in projections.values())>=100
        ytd_ppg={} if closed else cached[1] if cached else self.prior_ytd_ppg(week)
        metadata=weekly_metadata(self,metadata,week)
        injuries_checked_at=dt.datetime.now(dt.timezone.utc).isoformat()
        injuries={pid: dict(status=p['injuryStatus'], details=p['injuryDetails'])
                  for pid,p in metadata.items() if p['injuryStatus']}
        detail_players={p['id']:positions[p['id']] for f in result.values() for p in many(f.get('players',{}).get('player')) if p['id'] in positions}
        details=self.scoring_details(week,detail_players)
        metadata=historical_metadata(metadata,details,week)
        calibration=load_calibration(self.league)
        if closed:
            # The complete calibrated inputs already include kickoff start counts.
            calibration={'conditionalLiveModel':calibration.get('conditionalLiveModel')}
        else:
            calibration=with_start_counts(calibration,self,week,live)
        for fid,f in sorted(result.items()):
            candidates=[];projected_candidates=[];starters=[];bench=[];unknown=False;potential_complete=True
            rows=many(f.get('players',{}).get('player'))
            submitted_ids=verified_starters(rows,f)
            for p in rows:
                current,score_source,score_updated=current_player_score(p,details.get(p['id']))
                projected=player_projection({**p,'score':current},metadata,projections,games,ytd_ppg,calibration,fs_feed_available)
                projected.update(scoreSource=score_source,scoreUpdatedAt=score_updated,mflReportedScore=number(p.get('score',0)))
                key=(fid,p['id'])
                # Membership comes exclusively from the current MFL franchise.
                starter=p['id'] in submitted_ids
                state=status.get(key)
                preserve_projection(projected,state,starter,prior.get(key),games,calibration.get('conditionalLiveModel'))
                if closed and not projected.get('nflGame') and key in prior:
                    old=prior[key][1]
                    for field in LOCK_FIELDS:
                        if field in old:
                            projected[field]=old[field]
                    projected['projectionSeconds']=0
                    projected['liveProjection']=projected['score']
                if starter:
                    starters.append(projected)
                    record_clock_observation(clock_diagnostics,projected,p.get('gameSecondsRemaining'),games.get(projected.get('nflTeam'),{}))
                elif state is not None:bench.append(projected)
                if state not in ['ROSTER','ACTIVE','STARTER','NONSTARTER']:continue
                if projected['gameStatus'] not in ['Final','Bye']:potential_complete=False
                pos=positions.get(p['id']);score=projected['score']
                if not pos:unknown=True
                else:
                    candidates.append((pos,score));projected_candidates.append((pos,projected['liveProjection']))
            score=round(sum(p['score'] for p in starters),1);potential=None if unknown else max(score,legal_potential(candidates,rules))
            projected_score=round(sum(p['liveProjection'] for p in starters),6)
            projected_potential=None if unknown else max(projected_score,legal_potential(projected_candidates,rules,6))
            teams.append(dict(id=fid,lineupSubmittedAt=submitted.get(fid),lineupDefaulted=fid in submitted and submitted[fid] is None,score=score,mflReportedScore=number(f['score']),potential=potential,potentialComplete=potential_complete and not unknown,projectedScore=projected_score,projectedPotential=projected_potential,starters=starters,bench=bench,opponentIds=opponents[fid],**starter_progress(starters),**unit_summary(starters)))
        for t in teams:
            for p in t.get('starters',[])+t.get('bench',[]):p['scoringDetails']=details.get(p['id'])
        snapshot=dict(kickoffPolicy='kickoff-v1',metadataPaused=closed,league=self.league,season=self.season,week=week,sourceWeek=sourceweek,complete=sourceweek>17,bonusComplete=sourceweek>12,clockDiagnostics=clock_diagnostics,fetchedAt=dt.datetime.now(dt.timezone.utc).isoformat(),source='MFL fresh live raw stats with liveScoring fallback',teams=teams,injuries=injuries,injuriesCheckedAt=injuries_checked_at,completed=previous,provisional=True,unitOnFieldDefinition=UNIT_ON_FIELD_DEFINITION)
        try:
            from live_win_probability import add_probabilities,load_model
            return add_probabilities(snapshot,load_model(self.league)) if include_bonus else add_probabilities(snapshot,load_model(self.league),include_bonus=False,postseason_context=postseason_context)
        except Exception as error:
            print('Live probability unavailable; retaining live scores:',type(error).__name__,flush=True)
            snapshot['liveProbabilityUnavailable']=True
            return snapshot

def github(path,token,method='GET',data=None):
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','User-Agent':'GM-Dashboard-Live-Bonus-Watch'}
    payload=None if data is None else json.dumps(data).encode();req=urllib.request.Request('https://api.github.com/repos/'+path,data=payload,headers=headers,method=method)
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
def archive_record(snapshot):
    record=dict(schemaVersion=1,collectorCommit=os.environ.get('GITHUB_SHA'),snapshot=snapshot)
    raw=json.dumps(record,separators=(',',':'),allow_nan=False,sort_keys=True).encode()
    digest=hashlib.sha256(raw).hexdigest()
    stamp=dt.datetime.fromisoformat(snapshot['fetchedAt'].replace('Z','+00:00')).astimezone(dt.timezone.utc)
    path=f"archive/{snapshot['season']}/week-{snapshot['week']:02d}/{stamp:%Y-%m-%d}/{stamp:%H%M%S.%f}Z-{digest[:12]}.json.gz"
    return path,gzip.compress(raw,mtime=0),raw

def usable_forecast(snapshot):
    """A complete matchup map may be empty only for a postseason bye."""
    teams = snapshot.get('teams') or []
    if (snapshot.get('forecastsPending') or snapshot.get('liveProbabilityUnavailable')
            or not snapshot.get('liveProbabilityModel') or len(teams) != 32
            or not all(isinstance(t, dict) for t in teams)
            or {t.get('id') for t in teams} != IDS):
        return False
    scheduled = False
    for team in teams:
        score = team.get('projectedScore')
        opponents = team.get('opponentIds')
        odds = team.get('liveMatchups')
        if (type(score) not in (int, float) or not math.isfinite(score)
                or not isinstance(opponents, list) or not isinstance(odds, dict)
                or not all(isinstance(o, str) and o in IDS and o != team['id'] for o in opponents)
                or set(odds) != set(opponents) or (not odds and snapshot['week'] <= 12)):
            return False
        for row in odds.values():
            if not isinstance(row, dict) or not all(
                    type(row.get(k)) in (int, float) and 0 <= row[k] <= 1
                    for k in ('win', 'tie', 'loss')):
                return False
            scheduled = True
    return scheduled


def ensure_live_seed_watch(snapshot, model=None):
    if not 13 <= snapshot.get('week', 0) <= 17 or (snapshot.get('liveSeedWatch') and snapshot.get('liveSeedWatchBasis') == 'all-play-within-branch'):
        return
    snapshot.pop('liveSeedWatch', None)
    snapshot.pop('liveSeedWatchBasis', None)
    from live_win_probability import attach_h2h_probabilities, attach_seed_watch, load_model
    seed_teams = [dict(team) for team in snapshot['teams']]
    model = model if model is not None else load_model(snapshot['league'])
    samples, _ = attach_h2h_probabilities(seed_teams, model)
    attach_seed_watch(snapshot, samples)
    if not snapshot.get('liveSeedWatch'):
        raise ValueError('Seed Watch requires a complete conference seed field')


def publish(repo,token,snapshot,starter_cache=None):
    if snapshot.get('bonusSnapshot', {}).get('week') == 12 and usable_forecast(snapshot):
        try:
            ensure_live_seed_watch(snapshot)
        except (OSError, KeyError, TypeError, ValueError) as error:
            print('Seed Watch forecast unavailable:', type(error).__name__, flush=True)
    # Latest display and immutable calibration evidence advance in one commit.
    try:head=github(repo+'/git/ref/heads/'+BRANCH,token)['object']['sha']
    except urllib.error.HTTPError as e:
        if e.code!=404:raise
        tree=github(repo+'/git/trees',token,'POST',{'tree':[{'path':'README.md','mode':'100644','type':'blob','content':'Generated public MFL live scores and timestamped calibration snapshots. Official forecasts and results are maintained on main.\n'}]});commit=github(repo+'/git/commits',token,'POST',{'message':'Initialize public live Bonus Game data','tree':tree['sha'],'parents':[]});github(repo+'/git/refs',token,'POST',{'ref':'refs/heads/'+BRANCH,'sha':commit['sha']});head=commit['sha']
    path,compressed,_=archive_record(snapshot)
    blob=github(repo+'/git/blobs',token,'POST',dict(encoding='base64',content=base64.b64encode(compressed).decode()))
    for attempt in range(3):
        try:
            state=github(repo+'/contents/watch-state.json?ref='+head,token)
            current=json.loads(base64.b64decode(state['content']))
        except urllib.error.HTTPError as error:
            if error.code!=404:raise
            current=None
        if not snapshot_advances(current,snapshot):
            # A concurrent score refresh can win the minute without changing
            # the official inputs. Skip this write but keep collecting.
            if (not current.get('complete') and
                    all(current.get(k, default) == snapshot.get(k, default) for k, default in
                        [('season', None), ('week', None), ('officialCorrectionWeek', 0),
                         ('officialCorrectionAt', '')])):
                print('Newer scrape already published. Retaining active Watch.', flush=True)
                return None
            return False
        parent=github(repo+'/git/commits/'+head,token)
        marker={key:snapshot[key] for key in ('league','season','week','fetchedAt')};marker['complete']=snapshot.get('complete',False)
        marker.update(officialCorrectionWeek=snapshot.get('officialCorrectionWeek',0),officialCorrectionAt=snapshot.get('officialCorrectionAt',''))
        if starter_cache:
            marker['starterCache'] = starter_cache
        entries=[dict(path='live.json',mode='100644',type='blob',content=json.dumps(snapshot,separators=(',',':'),allow_nan=False)),dict(path=path,mode='100644',type='blob',sha=blob['sha']),dict(path='watch-state.json',mode='100644',type='blob',content=json.dumps(marker))]
        if usable_forecast(snapshot):
            entries.append({**entries[0], 'path': 'gameday.json'})
        if snapshot.get('liveSeedWatch'):
            saved = {key: snapshot[key] for key in ('league','season','week','fetchedAt','liveSeedWatch','liveSeedWatchBasis')}
            entries.append(dict(path='seed-watch.json',mode='100644',type='blob',
                                content=json.dumps(saved,separators=(',',':'),allow_nan=False)))
        tree=github(repo+'/git/trees',token,'POST',dict(base_tree=parent['tree']['sha'],tree=entries))
        commit=github(repo+'/git/commits',token,'POST',dict(message='Archive live probabilities and refresh live standings',tree=tree['sha'],parents=[head]))
        try:
            github(repo+'/git/refs/heads/'+BRANCH,token,'PATCH',dict(sha=commit['sha'],force=False))
            print('Archived calibration snapshot:',path,flush=True)
            return True
        except urllib.error.HTTPError as error:
            if error.code not in [409,422] or attempt==2:raise
            head=github(repo+'/git/ref/heads/'+BRANCH,token)['object']['sha']

def scheduled_forecast(collector, root):
    """Use the running Watch collector and its cached inputs, without a Vercel invocation."""
    collector.use_history=True
    data = collector.collect()
    collector.kickoff_snapshot = data
    return data


def fresh_forecast(snapshot, league, season, minimum, now):
    # A manual scores-only refresh also advances watch-state.json.
    age = now - dt.datetime.fromisoformat(snapshot['fetchedAt'])
    return (snapshot['league'] == league and snapshot['season'] == season
            and minimum <= snapshot['week'] <= 17
            and dt.timedelta() <= age < dt.timedelta(minutes=55)
            and (snapshot['week'] > 12 or not snapshot.get('liveBonusProbabilityUnavailable'))
            and usable_forecast(snapshot))


def watch_read_deferred(error):
    return str(error) in ('MFL coordinator unavailable; request withheld',
                          'MFL permit deadline exceeded; request withheld',
                          'Public reference deferred')


def single_refresh(collector, root):
    """One delayed re-collection on a transient read failure, never retry publish."""
    try:
        return scheduled_forecast(collector, root)
    except CoordinationError as error:
        if not watch_read_deferred(error) or getattr(collector, '_mfl_resume_at', None) is not None:
            raise
        print('MFL permit unavailable. Rechecking forecast in 60 seconds.', flush=True)
        time.sleep(60)
    except MFLReadExhausted as error:
        cause = error.__cause__
        if (not transient_public_read(cause) or getattr(cause, 'code', None) == 429
                or getattr(collector, '_mfl_resume_at', None) is not None):
            raise
        print('Transient MFL read exhausted. Checking forecast again in 60 seconds.', flush=True)
        time.sleep(60)
    return scheduled_forecast(collector, root)


def main():
    p=argparse.ArgumentParser();p.add_argument('--league',choices=['ADL','FAFL'],required=True);p.add_argument('--once',action='store_true');p.add_argument('--dry-run',action='store_true');p.add_argument('--preview-week',type=int);p.add_argument('--rollover-after-week',type=int);p.add_argument('--source-run');a=p.parse_args();now=dt.datetime.now(dt.timezone.utc)
    if a.rollover_after_week is not None and (not a.once or not a.source_run):p.error('Rollover requires --once and --source-run')
    if a.dry_run and not a.once:p.error('Dry run requires --once')
    if a.preview_week is not None and (not a.dry_run or not 1<=a.preview_week<=17):p.error('Preview week requires --dry-run and a week from 1 to 17')
    if not a.once and not near_window(now):print('Outside live-watch hours; no upstream requests.');return
    season=current_season()
    root=Path(__file__).resolve().parents[1]
    path=root/'data/refresh_receipts/corrections.json'
    receipt=json.loads(path.read_text()) if path.exists() else {}
    correction_minimum=correction_next_week(receipt,a.league,season,a.rollover_after_week,a.source_run)
    minimum=max(correction_minimum,published_postseason_week(root,a.league,season))
    if a.preview_week is not None:minimum=max(minimum,a.preview_week)
    collector=Collector(a.league,season,minimum)
    stop=time.monotonic()+345*60
    while time.monotonic()<stop:
        now=dt.datetime.now(dt.timezone.utc)
        if window(now) or a.once:
            try:
                if a.dry_run or a.rollover_after_week is not None:
                    data = collector.collect()
                elif a.once and os.environ.get('GITHUB_EVENT_NAME') in ('schedule', 'workflow_dispatch'):
                    from mfl_budget import CoordinationError
                    try:
                        data = single_refresh(collector, root)
                    except CoordinationError as error:
                        if watch_read_deferred(error):
                            if str(error) == 'Public reference deferred':
                                print('Shared public directory still deferred after recheck.', flush=True)
                            print('Error: live watch snapshot read withheld by coordinator', flush=True)
                        raise
                else:
                    data = scheduled_forecast(collector, root)
                if correction_minimum>1:
                    data.update(officialCorrectionWeek=receipt.get('week',0),officialCorrectionAt=receipt.get('completed_at',''))
                if a.dry_run:
                    print(json.dumps(dict(dry_run=True,league=a.league,week=data['week'],sourceWeek=data['sourceWeek'],teams=len(data['teams']),completedWeeks=[w['week'] for w in data['completed']],minimumWeek=minimum,liveProbabilityUnavailable=data.get('liveProbabilityUnavailable',False),liveBonusProbabilityUnavailable=data.get('liveBonusProbabilityUnavailable',False))));return
                published = publish(os.environ['GITHUB_REPOSITORY'], os.environ['GH_TOKEN'], data, collector.starter_cache())
                if published is False:
                    print('Yielding outdated worker; the next worker will check out current official data.', flush=True)
                    return
                if published:
                    print('Updated', a.league, 'Week', data['week'], data['fetchedAt'], flush=True)
                    if data['complete']:
                        return
            except Exception as error:
                print('Live refresh failed; retaining last valid snapshot:',type(error).__name__,flush=True)
                if a.once:
                    if isinstance(error,MFLReadExhausted):print('Error: '+str(error),flush=True)
                    raise SystemExit(1)
            if a.once:return
        elif not near_window(now):return
        time.sleep(max(1,60-time.time()%60))
if __name__=='__main__':main()

