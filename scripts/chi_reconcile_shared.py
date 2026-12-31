"""One guarded official refresh using only surviving signed-in editorial evidence."""
from datetime import datetime, timezone, timedelta
from chi_snapshot_check import check
from urllib.error import HTTPError
from http.client import IncompleteRead
import json


def rejection(error):
    # Never log raw response text or credentials, even when the body is HTML.
    detail = f'HTTP {error.code}'
    try:
        data = json.loads(error.read(4096))
        if isinstance(data, dict):
            if data.get('code') in ('OFFICIAL_SOURCE_REGRESSION', 'OFFICIAL_SOURCE_CONFLICT',
                                    'SHARED_REVIEW_CHANGED', 'TARGET_INPUT_PENDING', 'TARGET_SOURCE_UNAVAILABLE'):
                detail += ' ' + data['code']
            if data.get('source') in ('injuries','player-directory','schedule','bye-weeks'):
                detail += ' ' + data['source']
    except (ValueError, OSError, TypeError, EOFError, IncompleteRead):
        pass
    finally:
        error.close()
    return detail

ENDPOINT = 'defensive-playing-news'


def instant(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('Missing time zone')
    return stamp


def index(targets):
    rows = targets['players']
    by_id = {str(row['id']):row for row in rows}
    if not rows or len(rows)!=len(by_id) or not all(key.isdecimal() for key in by_id):
        raise ValueError('Invalid target IDs')
    return by_id


def evidence(targets, snapshot, now):
    by_id = index(targets)
    retained = []
    for key, row in snapshot['players'].items():
        if row.get('source') != 'News-based estimate':
            continue
        player = by_id.get(key)
        if not player or player.get('state') != 'estimate-unavailable':
            continue
        if any(player.get(k)!=row.get(k) for k in ('team','position','kickoff','injury')):
            continue
        if player['kickoff'] <= now.timestamp()*1000:
            continue
        when = instant(row['updatedAt'])
        if not now-timedelta(hours=48) <= when <= now:
            continue
        item = {k:player[k] for k in ('id','name','team','position','kickoff')}
        item.update(status=player['injury'],percent=row['percent'],reviewedAt=row['updatedAt'],
                    rationale=row['rationale'].removesuffix(' This is an editorial estimate, not a calibrated model probability.'),
                    sources=row['sources'])
        retained.append(item)
    if not retained:
        raise ValueError('No supported reviews to carry forward; preserve nonempty publication')
    return retained


def reconcile(request, now=None):
    now = now or datetime.now(timezone.utc)
    targets = request(ENDPOINT,'&targets=all')
    week = targets['week']
    if targets['season']!=2026 or type(week)!=int or not 1<=week<=18:
        raise ValueError('Unsupported period')
    source = instant(targets['sourceUpdatedAt'])
    if not now-timedelta(hours=24) <= source <= now:
        raise ValueError('Invalid official time')
    shared = request(ENDPOINT,'&view=shared')['snapshot']
    feed = request('play-probabilities',f'&week={week}&view=shared')
    for obj in (shared,feed):
        if (obj['season'],obj['week'])!=(2026,week):
            raise ValueError('Period changed')
    if not shared['players'] or shared!=feed['shared'] or instant(shared['generatedAt'])>=now:
        raise ValueError('Conflicting shared views or newer review')
    if source <= instant(shared['sourceUpdatedAt']):
        return check(request,now)
    reviews = evidence(targets,shared,now)
    fresh = request(ENDPOINT,'&targets=all')
    if (fresh['season'],fresh['week'],instant(fresh['sourceUpdatedAt']))!=(2026,week,source) or index(fresh)!=index(targets):
        raise ValueError('Official targets changed during repair')
    if request(ENDPOINT,'&view=shared')['snapshot']!=shared:
        raise ValueError('Concurrent review')
    print('Reconcile Week',week,'targets',len(targets['players']),'retained reviews',len(reviews))
    try:
        request(ENDPOINT,value=dict(version=1,season=2026,week=week,
                                   generatedAt=now.isoformat(),players=reviews))
    except HTTPError as error:
        print('CHI reconciliation response', rejection(error), 'checking publication without retry')
    except OSError:
        # Lost acknowledgement: check observed state once, never replay.
        print("CHI acknowledgement unavailable, checking publication without retry")
    result = check(request,now)
    for item in reviews:
        saved = result['players'][str(item['id'])]
        if (saved.get('percent'),saved.get('sources'),saved.get('updatedAt')) != (item['percent'],item['sources'],item['reviewedAt']):
            raise ValueError('Review evidence mismatch')
    print('Verified preserved review percentages, dates and citations')
