from chi_read_recovery import guarded, allow_readback, verified_snapshot
import time
READ_DEADLINE = time.monotonic() + 255
from http.client import IncompleteRead
import collections
import datetime as dt
import html
import json
import os
import re
import unicodedata
import urllib.error
import urllib.request

SITE = 'https://chi-team-tools.fili-mikey.chatgpt.site'
ENDPOINT = 'defensive-playing-news'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

@guarded
def request(endpoint, query='', value=None):
    token = os.environ['CHI_SITE_SERVICE_TOKEN'].removeprefix('Bearer ').strip()
    if not token:
        raise RuntimeError('The CHI Site credential is unavailable')
    url = SITE + '/api/' + endpoint + ('?worker=1' + query if value is None else '?scope=all')
    req = urllib.request.Request(url, method='GET' if value is None else 'PUT', data=None if value is None else json.dumps(value, allow_nan=False).encode(),
        headers={'OAI-Sites-Authorization': 'Bearer ' + token, 'X-CHI-Hover-Authorization': 'Bearer ' + token,
                 'Content-Type': 'application/json', 'User-Agent': 'CHI-Tools-GitHub-Refresh/1.0'})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=25) as response:
        return json.load(response)

def get(query):
    return request(ENDPOINT, query)

if os.environ.get('CHI_VERIFY_ONLY') == 'true':
    from chi_snapshot_check import check
    try:
        check(request)
    except urllib.error.HTTPError as error:
        raise SystemExit(f'CHI verification HTTP {error.code}') from None
    except Exception as error:
        raise SystemExit('CHI verification unavailable: ' + type(error).__name__) from None
    raise SystemExit(0)

if os.environ.get('CHI_ROLLOVER_ONLY') == 'true':
    from chi_rollover import ensure_week
    ensure_week(request)
    raise SystemExit(0)

if os.environ.get('CHI_RECONCILE_ONLY') == 'true':
    from chi_reconcile_shared import reconcile
    reconcile(request)
    raise SystemExit(0)

targets=get('&targets=all')
older=get('').get('snapshot') or {}
already=get('&view=shared').get('snapshot') or {}
now=dt.datetime.now(dt.timezone.utc)
week=targets['week']
by_id={str(p['id']):p for p in targets['players']}
if not by_id or len(by_id)!=len(targets['players']) or not targets.get('sourceUpdatedAt'):
    raise RuntimeError('Missing or duplicate official injury targets')
reviewed={}
def normalized(v):
    return {'Q':'QUESTIONABLE','D':'DOUBTFUL','O':'OUT'}.get(str(v).upper(),str(v).upper())

previous_shared=[x for x in (already.get('players') or {}).values() if x.get('source')=='News-based estimate']
def same_week(snapshot):
    return snapshot.get('season')==targets['season'] and snapshot.get('week')==week
for item in [*(older.get('players') or [] if same_week(older) else []),*(previous_shared if same_week(already) else [])]:
    player=by_id.get(str(item['id']))
    if not player or player['state']!='estimate-unavailable':
        continue
    prior=item.get('reviewedAt') or item.get('updatedAt') or older.get('generatedAt')
    if not prior or now-dt.datetime.fromisoformat(prior.replace('Z','+00:00'))>dt.timedelta(hours=48):
        continue
    if normalized(player['injury'])!=normalized(item.get('status') or item.get('injury')):
        continue
    if any(player.get(key)!=item.get(key) for key in ('team','position','kickoff')):
        continue
    rationale=item['rationale'].removesuffix(' This is an editorial estimate, not a calibrated model probability.')
    reviewed[str(item['id'])]={key:player[key] for key in ('id','name','team','position','kickoff')}
    reviewed[str(item['id'])].update(status=player['injury'],percent=item['percent'],reviewedAt=prior,rationale=rationale,sources=item['sources'])
source_url=f'https://www.nfl.com/injuries/league/{targets["season"]}/reg{week}'
with urllib.request.urlopen(urllib.request.Request(source_url,headers={'User-Agent':'CHI-Tools-Runner/1.0'}),timeout=30) as response:
    from chi_injury_report import practice_source
    report=practice_source(response.read().decode('utf-8'),response.geturl(),targets['season'],week)
    source=report or ''
def name_key(value):
    value=' '.join(reversed(value.split(',',1))) if ',' in value else value
    value=unicodedata.normalize('NFKD',value.lower())
    return re.sub(r'[^a-z]','',' '.join(w for w in re.findall(r"[a-z'.-]+",value) if w.rstrip('.') not in ('jr','sr','ii','iii','iv')))
teams=dict(zip('Cardinals Falcons Ravens Bills Panthers Bears Bengals Browns Cowboys Broncos Lions Packers Texans Colts Jaguars Chiefs Raiders Chargers Rams Dolphins Vikings Patriots Saints Giants Jets Eagles Steelers Seahawks 49ers Buccaneers Titans Commanders'.split(),'ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GBP HOU IND JAC KCC LVR LAC LAR MIA MIN NEP NOS NYG NYJ PHI PIT SEA SFO TBB TEN WAS'.split()))
nfl_rows=collections.defaultdict(list)
for label,table in re.findall(r'<div class="d3-o-section-sub-title"><span>([^<]+)</span></div></div><div class="d3-o-table--horizontal-scroll"><table[^>]*>(.*?)</table>',source,re.S):
    if label not in teams:
        continue
    for row in re.findall(r'<tr>(.*?)</tr>',table,re.S):
        cells=[html.unescape(re.sub('<[^>]+>','',v)).strip() for v in re.findall(r'<td(?:\s[^>]*)?>(.*?)</td>',row,re.S)]
        if len(cells)==5:
            nfl_rows[(teams[label],name_key(cells[0]))].append(cells)
from chi_injury_report import validate_sparse_report
if report is None:
    print('NFL redirected to the previous week. Refreshing current official data without prior-week practice rows.')
else:
    validate_sparse_report(source, teams, nfl_rows)
ratings={
    'Full Participation in Practice': (90,40),
    'Limited Participation in Practice': (75,20),
    'Did Not Participate In Practice': (35,5),
}
count=0
for id,p in by_id.items():
    if id in reviewed or p['state']!='estimate-unavailable' or normalized(p['injury']) not in ('QUESTIONABLE','DOUBTFUL') or not p.get('name'):
        continue
    candidates=nfl_rows.get((p['team'],name_key(p['name'])),[])
    if len(candidates)!=1:
        continue
    name,_,detail,practice,status=candidates[0]
    if practice not in ratings or (status and normalized(status)!=normalized(p['injury'])):
        continue
    percent=ratings[practice][int(normalized(p['injury'])=='DOUBTFUL')]
    reviewed[id]={key:p[key] for key in ('id','name','team','position','kickoff')}
    reviewed[id].update(status=p['injury'],percent=percent,reviewedAt=now.isoformat(),
        rationale=f"{name}: {practice} in the official Week {week} practice report. MFL listed {p['injury']}. This provisional estimate uses practice participation and the current designation.",
        sources=[dict(title=f'Official NFL Week {week} practice report checked {now.date().isoformat()}',url=source_url,publishedAt=now.date().isoformat())])
    count+=1

batch=dict(version=1,season=targets['season'],week=week,generatedAt=now.isoformat(),players=list(reviewed.values()))
if not reviewed and already.get('players'):
    verified_snapshot(request, ENDPOINT, targets, already['generatedAt'], READ_DEADLINE, already)
    print(f'Verified existing Week {week} coverage on both paths without replacing reviews.')
    raise SystemExit(0)
try:
    request(ENDPOINT,value=batch)
except urllib.error.HTTPError as error:
    if not allow_readback(error):
        raise
    error.close()
except (urllib.error.URLError,TimeoutError,ConnectionError,IncompleteRead):
    # A lost response may follow a committed batch. Only read back.
    pass
shared=verified_snapshot(request, ENDPOINT, get('&targets=all'), batch['generatedAt'], READ_DEADLINE)
players=shared['players']
counts=collections.Counter(row['state'] for row in players.values())
print(f'Verified Week {week} on both read paths. Coverage: {dict(counts)}')
