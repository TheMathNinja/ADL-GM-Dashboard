"""Read-only end-to-end audit, independent of Thursday score-change detection."""
import argparse
import csv
import gzip
import html
import io
import json
import os
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from football_season import current_season, scheduled_week, EASTERN
from mfl_budget import guarded_open
from mfl_changes import CODES, identity, parse_news, read_events, corrected_events
from weekly_scoring_audit import diagnose
from mfl_stat_details import raw_stats, details_from_raw
from score_readiness import request, rows, ROOT
from score_corrections import snapshot

FIELDS = dict(TK='def_tackles_solo', AS='def_tackle_assists', PD='def_pass_defended',
              QH='def_qb_hits', TKL='def_tackles_for_loss', TGT='targets',
              OFC='fumble_recovery_own', FF='def_fumbles_forced', ICY='def_interception_yards',
              KY='kickoff_return_yards', FUO='fumbles_total')
LEAGUES = {'ADL': ('60206','www46'), 'FAFL': ('22686','www43')}


def notices(text, week):
    articles = [a.split('</td>')[0] for a in re.split(r'<th[^>]*>', text, flags=re.I)
                if re.match(rf'\s*Stat Changes for Week #{week}\s', a)]
    changes = parse_news(text).get(week, {})
    count = sum(map(len, changes.values()))
    if len(articles) != 1 or not count or len(re.findall(r'<li\b', articles[0], re.I)) != count:
        raise ValueError('Missing, ambiguous or unsupported Site News changes')
    return changes


def release(path):
    url = 'https://github.com/nflverse/nflverse-data/releases/download/' + path
    with guarded_open(urllib.request.urlopen, url, timeout=90) as response:
        body = response.read()
    if path.endswith('.gz'):
        body = gzip.decompress(body)
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(body), encoding='utf-8-sig'))


def nfl_data(year, week, fetch=release):
    ids = defaultdict(set)
    for p in fetch('players/players.csv'):
        if p['espn_id'] and p['gsis_id']:
            ids[p['espn_id']].add(p['gsis_id'])
    stats, names, tackles = {}, defaultdict(set), Counter()
    for p in fetch(f'stats_player/stats_player_week_{year}.csv'):
        if p['season_type']=='REG' and int(p['season'])==year and int(p['week'])==week:
            gid = p['player_id']
            if gid in stats:
                raise ValueError('Duplicate nflverse weekly player')
            stats[gid] = p
            names[identity(p['player_display_name'])].add(gid)
    games = set()
    for play in fetch(f'pbp/play_by_play_{year}.csv.gz'):
        if play['season_type']!='REG' or int(play['week'])!=week or play['play_type']=='no_play':
            continue
        games.add(play['game_id'])
        for kind, limit in [('solo_tackle',2), ('tackle_with_assist',2), ('assist_tackle',4)]:
            for i in range(1, limit+1):
                gid = play[f'{kind}_{i}_player_id']
                if gid:
                    label = 'Assists' if kind=='assist_tackle' else 'Tackles'
                    if play['special_teams_play']=='1':
                        label = 'Special Teams ' + label
                    tackles[gid,label] += 1
    if len(games)<10 or games != {r['game_id'] for r in stats.values()}:
        raise ValueError('Incomplete nflverse weekly or play-by-play coverage')
    return ids, stats, names, tackles


def nfl_value(nfl, name, player, label):
    ids, stats, names, tackles = nfl
    matches = ids.get(player.get('espn_id')) or names.get(name, set())
    if len(matches)!=1:
        return None
    gid, = matches
    stat = stats.get(gid)
    code = CODES[label]
    if code in ('TK','AS'):
        if not stat or label.startswith('Special Teams'):
            return tackles[gid,label] if stat or any(k[0]==gid for k in tackles) else None
        total = int(stat[FIELDS[code]])
        if code=='TK':
            total += int(stat['def_tackles_with_assist'])
        return total - tackles[gid,'Special Teams '+label]
    return float(stat[FIELDS[code]]) if stat else None


def compare_changes(changes, scores, players, raw, applied, nfl, errors):
    by_name = defaultdict(list)
    for pid, player in players.items():
        by_name[identity(player['name'])].append(pid)
    evidence = []
    for name, edits in changes.items():
        candidates = by_name[name]
        active = [pid for pid in candidates if pid in scores or pid in raw]
        unique = active or candidates
        pid = unique[0] if len(unique)==1 else None
        player = players.get(pid, {})
        title = player.get('name', name)
        if len(unique)>1:
            errors.append(f'{title}: ambiguous MFL identity')
        for label, old, new in edits:
            actual = nfl_value(nfl, name, player, label)
            if actual != new:
                errors.append(f'{title}: {label} published {new}, nflverse {actual}')
            state = 'verified change'
            if pid not in scores:
                state = 'no MFL score'
                matches = nfl[2].get(name, set())
                long_snapper = len(matches)==1 and nfl[1][next(iter(matches))].get('position')=='LS'
                if pid in raw or not long_snapper:
                    errors.append(f'{title}: no MFL player score')
            elif pid not in applied:
                code = CODES[label]
                fields = raw.get(pid, {})
                value = int(fields.get(code, 0))
                if code in ('TK','AS'):
                    defense = int(fields.get(code+'D', 0))
                    value = value-defense if label.startswith('Special Teams') else defense
                if value == new and pid in raw:
                    state = 'already in raw stats'
                else:
                    state = 'unverified'
                    errors.append(f'{title} ({pid}): {label} {old} to {new} not verified in MFL scoring')
            evidence.append(dict(id=pid, player=title, stat=label, before=old, after=new,
                                 nflverse=actual, status=state))
    return evidence


def check_teams(results, archive, scores, errors):
    clubs = rows(results.get('franchise')) + [t for g in rows(results.get('matchup'))
                                              for t in rows(g.get('franchise'))]
    saved = {t['id']:t for t in archive['teams']}
    seen = set()
    for t in clubs:
        fid = t['id']
        if fid=='BYE':
            continue
        if fid in seen or fid not in saved:
            errors.append(f'Unexpected franchise {fid}')
            continue
        seen.add(fid)
        team = saved[fid]
        lineup = [p for p in rows(t['player']) if p['status']=='starter']
        start = {p['id'] for p in lineup}
        if (not start or len(start)!=len(lineup) or start!=set(filter(None,t['starters'].split(',')))
                or start!={p['id'] for p in team['starters']}):
            errors.append(f'{fid}: starting lineup mismatch')
        total = round(sum(scores.get(pid,0) for pid in start),1)
        if total!=float(t['score']) or total!=team['score']:
            errors.append(f"{fid}: starters {total}, MFL {t['score']}, dashboard {team['score']}")
        roster = {p['id']:float(p.get('score') or 0) for p in rows(t['player'])}
        ours = team['starters'] + team['bench']
        if roster!={p['id']:p['score'] for p in ours} or len(roster)!=len(ours):
            errors.append(f'{fid}: dashboard roster or player score mismatch')
        for p in ours:
            pid = p['id']
            score = scores.get(pid,0)
            if roster.get(pid)!=score:
                errors.append(f'{fid}/{pid}: weeklyResults differs from playerScores')
            detail = p.get('scoringDetails') or {}
            if score and not detail or detail and (detail['total']!=score or
                    round(sum(r['points'] for r in detail['rows']),1)!=score):
                errors.append(f'{fid}/{pid}: player breakdown mismatch')
    if len(seen)!=32 or seen!=set(saved) or len(archive['teams'])!=32:
        errors.append('Incomplete 32-team coverage')
    return len(seen)


def reconcile(root, league, year, week, scores, results, players, rules, raw, changes, nfl):
    errors = []
    lid = LEAGUES[league][0]
    base = root/'docs/bonus-games/matchups'
    archive = json.loads((base/f'week-{week:02}.json').read_bytes())
    if (archive['league'],archive['season'],archive['week'],archive['final'])!=(league,year,week,True) or int(results['week'])!=week:
        raise ValueError('Wrong week, league or incomplete publication')
    labels = json.loads((root/'data/mfl_stat_labels.json').read_bytes())
    fixed, applied = corrected_events(raw, changes, scores, players, rules, labels, year, lid, week)
    stats, stamp = raw_stats(raw)
    corrections = compare_changes(changes, scores, players, stats, applied, nfl, errors)
    positions = {pid:players[pid]['position'] for pid in scores if pid in players}
    details = details_from_raw(fixed, rules, positions, year, lid, week, labels)
    history = {}
    for path in (base/'player-history').glob('*.json'):
        shard = json.loads(path.read_bytes())
        if shard['league']!=league or shard['season']!=year or shard['through']<week:
            raise ValueError('Stale player history')
        history.update(shard['players'])
    published = {pid:games[week-1] for pid,games in history.items()
                 if len(games)>=week and games[week-1] and games[week-1][0] is not None}
    if published.keys()!=scores.keys():
        errors.append(f'Player coverage mismatch: {len(published.keys() ^ scores.keys())} ids')
    saved = json.loads((root/'data/processed_player_scores.json').read_bytes())
    receipt = saved['weeks'].get(str(week))
    if not receipt:
        errors.append('Missing processed player score snapshot')
    else:
        previous = {k:float(v) for k,v in receipt['scores'].items()}
        if saved['season']!=year or saved['league_id']!=lid or receipt['week']!=week:
            errors.append('Invalid processed score snapshot identity')
        for pid in sorted(previous.keys() | scores.keys()):
            if previous.get(pid)!=scores.get(pid):
                errors.append(f'{pid}: processed snapshot {previous.get(pid)}, MFL {scores.get(pid)}')

    def events(detail):
        return sorted((r['event'],r['points']) for r in detail.get('rows',[]) if r['points'])

    differences = []
    for pid, score in scores.items():
        detail = details.get(pid)
        if not detail or detail['total']!=score:
            if detail:
                differences.append(dict(id=pid,name=players[pid].get('name',pid),
                    calculated=detail['total'],official=score,difference=round(detail['total']-score,6)))
            errors.append(f'{pid}: MFL event calculation differs from {score} or is missing')
            continue
        line = published.get(pid)
        if not line or line[0]!=score or round(sum(r[1] for r in line[2]),1)!=score:
            errors.append(f'{pid}: dashboard history differs from {score}')
        elif sorted((k,v) for k,v in line[2] if v)!=events(detail):
            errors.append(f'{pid}: player history events differ')
    for t in archive['teams']:
        for p in t['starters']+t['bench']:
            detail = p.get('scoringDetails') or {}
            if (detail and detail.get('week')!=week) or events(detail)!=events(details.get(p['id'],{})):
                errors.append(f"{t['id']}/{p['id']}: matchup events differ")
    count = check_teams(results, archive, scores, errors)
    diagnosis = diagnose(scores,players,raw,rules,labels,changes,differences,year,lid,week)
    if diagnosis['missingFromMFL']:
        errors.append('Published corrections absent from MFL player totals')
    return dict(players=len(scores), teams=count, raw_timestamp=stamp,reconciliation=diagnosis,
                corrections=corrections, errors=errors)


def run(league, year, week):
    lid, host = LEAGUES[league]
    def export(kind, suffix=''):
        url = f'https://api.myfantasyleague.com/{year}/export?TYPE={kind}&L={lid}{suffix}&JSON=1'
        return request(url)[kind]
    def points():
        return snapshot(export('playerScores',f'&W={week}&COUNT=10000'),year,lid,week)
    before = points()
    scores = {pid:float(v) for pid,v in before['scores'].items()}
    players = {p['id']:p for p in rows(export('players','&DETAILS=1')['player'])}
    rules = export('rules')
    results = export('weeklyResults',f'&W={week}')
    raw = read_events(year,week)
    url = f'https://{host}.myfantasyleague.com/{year}/site_news?L={lid}'
    with guarded_open(urllib.request.urlopen,url,timeout=30) as response:
        changes = notices(response.read(4000000).decode('utf8','replace'),week)
    report = reconcile(ROOT,league,year,week,scores,results,players,rules,raw,changes,nfl_data(year,week))
    report['player_score_digest'] = before['digest']
    if before['digest']!=points()['digest']:
        report.pop('reconciliation',None)
        report['errors'].append('MFL player scores changed during audit')
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('league', choices=LEAGUES)
    parser.add_argument('--week',type=int,choices=range(1,18))
    args = parser.parse_args()
    year = current_season()
    now = datetime.now(EASTERN)
    week = args.week or scheduled_week(now.date(),year)
    if week is None:
        print('No league correction week scheduled')
        return
    report = dict(league=args.league, season=year, week=week, checked_at=now.isoformat(),
                  revision=os.getenv('GITHUB_SHA'), errors=[])
    try:
        report.update(run(args.league,year,week))
    except Exception as exc:
        report['errors'].append(f'Incomplete audit: {type(exc).__name__}: {str(exc)[:200]}')
    report['status'] = 'needs review' if report['errors'] else 'verified'
    Path('correction-audit.json').write_text(json.dumps(report,indent=2))
    lines = [f"### {args.league} Week {week} correction audit — {report['status']}",
             f"{report.get('players',0)} player scores, {report.get('teams',0)} teams, "
             f"{len(report.get('corrections',[]))} Site News changes", '']
    diagnosis = report.get('reconciliation')
    if diagnosis is not None:
        for key, title in [('missingFromMFL','Corrections missing from MFL scores'),
                           ('eventFeedOnly','MFL score correct, raw event feed behind'),
                           ('unexplained','Unexplained scoring differences')]:
            lines.append(f"**{title} ({len(diagnosis[key])})**")
            for r in diagnosis[key]:
                expected = r.get('corrected', r.get('calculated'))
                raw = f", raw {r['raw']:.1f}" if 'raw' in r else ''
                lines.append(f"- {html.escape(r['name'])} ({r['id']}) — MFL {r['official']:.1f}{raw}, expected {expected:.1f}")
        if diagnosis['unverifiedNotices']:
            lines.append('Unverified notices — '+html.escape(', '.join(diagnosis['unverifiedNotices'])))
    lines.extend('- '+html.escape(e) for e in report['errors'][:40])
    for row in report.get('corrections',[]):
        lines.append("- {player}: {stat} {before} → {after}, nflverse {nflverse}, {status}".format(**row))
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as stream:
            stream.write('\n'.join(lines)+'\n')
    if report['errors']:
        raise SystemExit('Correction reconciliation needs review. See correction-audit.json.')


if __name__=='__main__':
    main()
