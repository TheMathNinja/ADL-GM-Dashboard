"""Reconcile previously certified Bonus Games. First publication stays with the bridge."""
import argparse
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from bonus_source_snapshot import reports_digest, validate_snapshot
from football_season import EASTERN, current_season, season_year
from mfl_standings import Standings, require
from score_corrections import correction_available_at, snapshot
from score_readiness import ROOT, mfl, number, rows
from verify_bonus_receipt import validate_bonus_receipt
from write_mfl import HOSTS

WEEKS = (3, 6, 9, 12)
IDS = {f'{i:04}' for i in range(1, 33)}
STATE = ROOT/'data/bonus_mfl_corrections.json'
WEEKLY = ROOT/'data/bonus_mfl_sync_metadata.json'


def plan(reports, due):
    run = subprocess.run(['node', str(ROOT/'scripts/bonus_plan.cjs')],
                         input=json.dumps(dict(reports=reports, due=due)), text=True,
                         stdout=subprocess.PIPE, check=True)
    return json.loads(run.stdout)


def indexed(results):
    out = {}
    for group in results:
        week = group['week']
        ranks = set()
        for row in group['rows']:
            require(set(row)=={'id','week','W','L','T','note'}, 'Unexpected receipt fields')
            note = re.fullmatch(r'Q([1-4]) Bonus Game \(#(\d+) - (\d+(?:\.5)?) APW\)(?: \+ RS Bonus Game ([WLT]))?', row['note'])
            require(note and int(note[1])*3==week and bool(note[4])==(week==12)
                    and float(note[3])<=93, 'Nonstandard adjustment in receipt')
            rank = int(note[2])
            ranks.add(rank)
            results_text = ('W' if rank<=15 else 'T' if rank<=17 else 'L') + (note[4] or '')
            key = week,row['id']
            require(key not in out and all(results_text.count(k)==row[k] for k in 'WLT'),
                    'Duplicate or inconsistent Bonus Game')
            out[key] = row
        require(ranks==set(range(1,33)), 'Incomplete Bonus ranking')
    return out


def prior(league, year, now):
    candidates = []
    for path in (WEEKLY, STATE):
        if not path.exists():
            continue
        ack = json.loads(path.read_text())
        if ack['season'] < year:
            continue
        week = ack['week']
        require(1<=week<=17, 'Wrong prior publication week')
        validate_bonus_receipt(ack,league,year,week)
        stamp = datetime.fromisoformat(ack['verified_at'].replace('Z','+00:00'))
        require(stamp<=now and season_year(stamp)==year, 'Receipt timestamp outside season')
        if ack['due_weeks']:
            require(stamp>=correction_available_at(year,max(ack['due_weeks'])), 'Premature receipt')
            candidates.append((stamp,ack))
    if not candidates:
        return None
    latest = max(candidates, key=lambda item:item[0])[1]
    require(all(len(a['due_weeks'])<=len(latest['due_weeks']) for _,a in candidates),
            'A newer receipt omitted a verified quarter')
    return latest


def week_scores(league, year, week, positions, verify_players):
    lid = HOSTS[league][1]
    feed = mfl('weeklyResults',year,lid,week)
    require(int(feed['week'])==week, 'MFL returned another week')
    teams = rows(feed.get('franchise')) + [t for game in rows(feed.get('matchup'))
                                           for t in rows(game.get('franchise'))]
    require(len(teams)==32 and {t['id'] for t in teams}==IDS, 'Expected all 32 unique teams')
    scores = None
    if verify_players:
        scores = snapshot(mfl('playerScores',year,lid,week),year,lid,week)['scores']
    for team in teams:
        players = rows(team['player'])
        require(players and len({p['id'] for p in players})==len(players), 'Duplicate or empty lineup')
        starters = [p for p in players if p['status']=='starter']
        require(starters and {p['id'] for p in starters}==set(filter(None,team['starters'].split(','))),
                'Incomplete starters')
        if scores is not None:
            for p in players:
                require(number(p.get('score') or 0)==number(scores.get(p['id'],0)), 'Player score mismatch')
        actual = number(team['score'])
        require(abs(actual-sum(number(p.get('score') or 0) for p in starters)) < .0001,
                'Starter total differs from team score')
        if positions is None:
            chosen = [p for p in players if p.get('shouldStart')=='1']
            require(chosen and abs(number(team['opt_pts'])-sum(number(p.get('score') or 0)
                    for p in chosen)) < .0001, 'Potential score mismatch')
    if positions is not None:
        from adl_optimal import apply_week
        apply_week(teams,positions)
    result = {}
    for t in teams:
        pts,pot = number(t['score']),number(t['opt_pts'])
        require(pot>=pts, 'Potential below actual score')
        result[t['id']] = pts,pot
    return result


def live_reports(league,year,last,verify_players=False):
    positions = None
    if league=='ADL':
        players = mfl('players',year,HOSTS[league][1],last)
        positions = {p['id']:p for p in rows(players['player'])}
        require(positions,'Missing ADL position directory')
    data = {k:{fid:[] for fid in sorted(IDS)} for k in ('TPF','PPF')}
    for week in range(1,last+1):
        for fid,(actual,potential) in week_scores(league,year,week,positions,verify_players).items():
            data['TPF'][fid].append(actual)
            data['PPF'][fid].append(potential)
    return data


def preflight(live, old, target):
    # Validate all quarters before replacing any one. A partial prior run
    # can leave an approved row missing or already at its new value.
    changes = {}
    for key,wanted in target.items():
        found = live.get(key)
        if found==wanted:
            continue
        require(found is None or found==old[key], f'Unrecognized MFL adjustment at {key}, review required')
        changes.setdefault(key[0],{})[key[1]] = wanted
    return changes


def reconcile(client, old, target, apply):
    form = client.read()
    initial = form.rows
    groups = preflight(initial,old,target)
    for week,changes in groups.items():
        # Confirm both sets of controls before starting a two-step replacement.
        form.additions(week,changes)
        form.removals(week,[fid for fid in changes if (week,fid) in initial])
        print(f'Week {week}: {len(changes)} adjustment(s), franchise IDs {sorted(changes)}')
    if not apply or not groups:
        return groups
    expected = initial.copy()
    for week,changes in groups.items():
        form = client.read()
        require(form.rows==expected,'Standings changed after review')
        existing = [fid for fid in changes if (week,fid) in expected]
        form.additions(week,changes)
        if existing:
            form = client.submit(form.removals(week,existing))
            for fid in existing:
                del expected[week,fid]
            require(form.rows==expected, 'Removal not confirmed, no additions submitted')
        # A deletion and insertion are separate MFL operations. Confirm
        # the exact gap again before a single recovery attempt. Never
        # repeat a removal or submit an already restored adjustment.
        wanted = {**expected, **{(week,fid):val for fid,val in changes.items()}}
        form = client.submit(form.additions(week,changes))
        if form.rows!=wanted:
            time.sleep(5)
            form = client.read()
            missing = {fid:row for fid,row in changes.items() if (week,fid) not in form.rows}
            confirmed = {key:row for key,row in wanted.items()
                         if key[0]!=week or key[1] not in missing}
            require(form.rows==confirmed, 'Unexpected change after MFL submission')
            if missing:
                form = client.submit(form.additions(week,missing))
        expected = wanted
        require(form.rows==expected,'Replacement not confirmed, fresh reconciliation required')
    require(form.rows=={**initial,**target}, 'Unrelated adjustment changed')
    return groups


def run(league, apply, source=None):
    year,now = current_season(),datetime.now(EASTERN)
    require(year==season_year(now), 'Wrong active season')
    if os.environ.get('GITHUB_ACTIONS'):
        require(os.environ['GITHUB_REPOSITORY']==f'TheMathNinja/{league}-GM-Dashboard'
                and os.environ['GITHUB_REF']=='refs/heads/main','Not the production league branch')
    previous = prior(league,year,now)
    if not previous:
        print('No previously certified Bonus Games this season')
        return
    due = previous['due_weeks']
    last = max(due)
    old = indexed(previous['results'])
    if source is not None:
        require(1<=source['week']<=17 and now>=correction_available_at(year,source['week']),
                'Weekly adjustments require finalized scores')
        # The weekly worker passes the exact signed-off score artifact, even
        # if a preliminary dashboard has already replaced the published CSV.
        reports = validate_snapshot(source,league,year,int(os.environ['READY_WEEK']),
                                    os.environ.get('SOURCE_RUN_ID') or os.environ['GITHUB_RUN_ID'])
        require(source['week']>=last,'Refusing stale weekly source')
        data = {k:{fid:v[:last] for fid,v in d.items()} for k,d in reports.items()}
    else:
        data = live_reports(league,year,last)
    results = plan(data,due)
    target = indexed(results)
    if target==old and source is not None:
        print('No change to previously certified Bonus Games')
        return
    client = Standings(league,year)
    # Validate current MFL scores again, including the individual player
    # export, before allowing any replacement or repair of missing rows.
    changes = preflight(client.read().rows,old,target)
    if changes or target!=old:
        require(live_reports(league,year,last,True)==data, 'Source drift, MFL changes blocked')
        # Long reads can outlive the commissioner's session. Take another
        # authenticated snapshot right before the edit.
        reconcile(client,old,target,apply)
    print(f'{league} {year}: checked {len(target)} prior adjustments, '
          f'{sum(map(len,changes.values()))} {"confirmed" if apply else "proposed"} changes')
    if source is None and apply and target!=old:
        stamp = datetime.now(timezone.utc).isoformat()
        ack = dict(league=league,season=year,week=last,mode='official',status='success',
                   due_weeks=due,results=results,verified_at=stamp,source_sha256=reports_digest(data),
                   run_id=os.environ['GITHUB_RUN_ID'])
        validate_bonus_receipt(ack,league,year,last)
        STATE.write_text(json.dumps(ack,indent=2)+'\n')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--league',choices=HOSTS,required=True)
    p.add_argument('--apply',action='store_true')
    args = p.parse_args()
    run(args.league,args.apply)
