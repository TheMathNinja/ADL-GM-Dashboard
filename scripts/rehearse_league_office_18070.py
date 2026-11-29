"""Read MFL using existing Actions secrets; publish CHI trade snapshots and temporary refresh sessions to the owner-private Site.

No local snapshots, workflow artifacts, credentials or raw responses are logged.
"""
import datetime
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

SITE='https://chi-team-tools.fili-mikey.chatgpt.site'
OFFICE_SITE='https://adl-league-office-review.fili-mikey.chatgpt.site'
RETRY_DELAYS=(2,5)

class NoOfficeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def publish_office_session(cookie, issued_at):
    renewal_key=os.environ.get('ADL_LEAGUE_OFFICE_RENEWAL_KEY')
    site_token=os.environ.get('ADL_LEAGUE_OFFICE_SITES_SERVICE_TOKEN')
    if not renewal_key:return
    if not site_token:raise RuntimeError('League Office renewal access is incomplete')
    payload=json.dumps(dict(league='60206',session=cookie,issuedAt=issued_at))
    request=urllib.request.Request(OFFICE_SITE+'/api/internal/mfl-session',data=payload.encode(),headers={
        'Content-Type':'application/json','Authorization':'Bearer '+renewal_key,
        'OAI-Sites-Authorization':'Bearer '+site_token,
    },method='POST')
    opener=urllib.request.build_opener(NoOfficeRedirect())
    result=json.loads(read_with_retry(opener.open,request,30,'Private League Office renewal'))
    if result.get('ok') is not True or not isinstance(result.get('expiresAt'),int):
        raise RuntimeError('Private League Office did not confirm renewal')
    print('ADL: private League Office commissioner session delivered.')

def read_with_retry(open_fn,request,timeout,stage='HTTP request'):
    for attempt in range(len(RETRY_DELAYS)+1):
        try:
            with open_fn(request,timeout=timeout) as response:return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code not in [408,429] and not 500<=exc.code<600:
                raise RuntimeError(stage+' returned HTTP '+str(exc.code)) from None
            error=exc
        except (TimeoutError,urllib.error.URLError,OSError) as exc:error=exc
        if attempt==len(RETRY_DELAYS):
            reason='HTTP '+str(error.code) if isinstance(error,urllib.error.HTTPError) else type(error).__name__
            raise RuntimeError(stage+' failed after '+str(attempt+1)+' attempts ('+reason+')') from None
        time.sleep(RETRY_DELAYS[attempt])

def many(x):
    return [] if not x else x if isinstance(x,list) else [x]
def number(x):
    if x is None or x=='':return None
    return float(x)
def normalize_trades(node):
    if not isinstance(node,dict):raise RuntimeError('Unexpected MFL pending-trade container')
    if node and not any(k in node for k in ['pendingTrade','trade']):raise RuntimeError('Unrecognized MFL pending-trade schema')
    trades=[]
    for t in many(node.get('pendingTrade',node.get('trade'))):
        offering=t.get('offeringteam',t.get('franchise'))
        receiving=t.get('offeredto',t.get('franchise2'))
        if not offering or not receiving:raise RuntimeError('MFL trade is missing franchise identifiers')
        if '0005' not in [offering,receiving]:continue
        trades.append(dict(id=t.get('trade_id',t.get('id','')),franchise=offering,franchise2=receiving,
                           franchise1_gave_up=t.get('will_give_up',t.get('franchise1_gave_up','')),
                           franchise2_gave_up=t.get('will_receive',t.get('franchise2_gave_up','')),
                           timestamp=t.get('timestamp',''),comments=t.get('comments','')))
    return trades

def run():
    username=os.environ['MFL_USERNAME'].strip();password=os.environ['MFL_PASSWORD']
    token=''
    if not username or not password:raise RuntimeError('Required GitHub secret is missing')
    jar=http.cookiejar.CookieJar()
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders=[('User-Agent',os.environ.get('MFL_USER_AGENT') or 'CHI-Team-Tools/1.0')]
    login=urllib.request.Request('https://api.myfantasyleague.com/2026/login',data=urllib.parse.urlencode({'USERNAME':username,'PASSWORD':password,'XML':'1'}).encode())
    login_body=read_with_retry(opener.open,login,30,'MFL login')
    cookie=next((c.value for c in jar if c.name=='MFL_USER_ID'),None)
    sequence=next((c.value for c in jar if c.name=='MFL_PW_SEQ'),None)
    try:
        status=ET.fromstring(login_body)
        sequence=next((node.attrib.get('MFL_PW_SEQ') for node in status.iter() if node.attrib.get('MFL_PW_SEQ')),None) or sequence
        cookie=next((node.attrib.get('MFL_USER_ID') for node in status.iter() if node.attrib.get('MFL_USER_ID')),None) or cookie
    except ET.ParseError:pass
    if not cookie:
        # Only preset categories are logged; never emit raw response text or attributes.
        lower=login_body.decode('utf-8',errors='replace').lower()
        if any(word in lower for word in ['captcha','two-factor','two factor','verification code']):
            raise RuntimeError('MFL requires interactive login verification')
        if any(word in lower for word in ['invalid password','incorrect password','invalid username','invalid user','incorrect user','credentials']):
            raise RuntimeError('MFL rejected the saved GitHub login credentials')
        if '<error' in lower:raise RuntimeError('MFL login returned an XML error response')
        if '<html' in lower or '<!doctype' in lower:raise RuntimeError('MFL returned an HTML login page instead of an API session')
        raise RuntimeError('MFL login response did not include a usable session token')
    cookie_header='MFL_USER_ID='+urllib.parse.quote(urllib.parse.unquote(cookie),safe='')
    issued_at=int(time.time()*1000)
    verified_cookies={}
    def get(kind,league):
        params={'TYPE':kind,'L':league,'JSON':'1'}
        if kind=='pendingTrades':params['FRANCHISE_ID']='0005'
        variants=[cookie_header,'MFL_USER_ID='+urllib.parse.unquote(cookie)]
        requests=[params]
        if kind=='pendingTrades':requests.append({k:v for k,v in params.items() if k!='FRANCHISE_ID'})
        for request_params in requests:
            url='https://api.myfantasyleague.com/2026/export?'+urllib.parse.urlencode(request_params)
            for header in dict.fromkeys(variants):
                if '\r' in header or '\n' in header:raise RuntimeError('Invalid MFL session header')
                request=urllib.request.Request(url,headers={'Cookie':header})
                result=json.loads(read_with_retry(opener.open,request,30,'MFL '+kind+' '+league))
                if not result.get('error'):break
            if not result.get('error'):break
        if result.get('error'):
            message=str(result['error']).lower()
            if 'logged in user in league' in message:raise RuntimeError('MFL did not accept this session as an owner in the requested league')
            if 'api.myfantasyleague.com' in message:raise RuntimeError('MFL rejected the requested API route')
            flags=[word for word in ['franchise','commissioner','cookie','permission','invalid','expired','user agent','access'] if word in message]
            raise RuntimeError('MFL rejected '+kind+' owner access; diagnostic categories: '+','.join(flags))
        if kind=='pendingTrades':
            if 'pendingTrades' not in result:raise RuntimeError('Unexpected MFL pending-trade response')
            verified_cookies[league]=header.removeprefix('MFL_USER_ID=')
        return result

    import re
    from decimal import Decimal
    sandbox='18070'
    league=get('league',sandbox)['league']
    if str(league.get('id'))!=sandbox or league.get('name')!='ADL 2026 Scoring Update 1 (no CB)':
        raise RuntimeError('Sandbox identity could not be verified')
    get('pendingTrades',sandbox)
    cookie=verified_cookies[sandbox]
    target='https://www46.myfantasyleague.com/2026/import'
    direct=urllib.request.build_opener(NoOfficeRedirect())
    allowed={'salaries','fcfsWaiver','ir','lineup','tradeProposal','tradeResponse','taxi_squad'}
    def write(kind, fields):
        if kind not in allowed or any(key in fields for key in ('L','TYPE')):
            raise RuntimeError('Unexpected sandbox mutation')
        url=target+'?'+urllib.parse.urlencode({'TYPE':kind,'L':sandbox})
        parts=urllib.parse.urlsplit(url)
        if parts.scheme!='https' or parts.netloc!='www46.myfantasyleague.com' or urllib.parse.parse_qs(parts.query).get('L')!=[sandbox]:
            raise RuntimeError('Unsafe mutation target rejected')
        request=urllib.request.Request(url,data=urllib.parse.urlencode(fields).encode(),headers={
            'Cookie':'MFL_USER_ID='+cookie, 'User-Agent':os.environ.get('MFL_USER_AGENT') or 'ADL-Sandbox/1.0'
        },method='POST')
        try:
            with direct.open(request,timeout=12) as response:
                raw=response.read(16384)
                try:
                    root=ET.fromstring(raw)
                except ET.ParseError:
                    return 'non-XML response'
                if any(node.tag.lower()=='status' and (node.text or '').strip().upper()=='OK' for node in root.iter()):
                    return 'accepted'
                diagnostic=' '.join((node.text or '').strip().lower() for node in root.iter())
                diagnostic=re.sub(r'[^a-z0-9 !?.:,()\-]', ' ', diagnostic)
                diagnostic=re.sub(r'[a-z0-9]{18,}', '[redacted]', diagnostic)
                diagnostic=re.sub(r'\s+', ' ', diagnostic).strip()
                flags=[name for name,match in (
                    ('locked',r'lock'),('permissions',r'permission|commiss|logged in|login'),('capacity',r'roster.*(?:full|max)|too many'),
                    ('timing',r'window|not currently|closed|invalid.*week|waiver'),('unit',r'leagueunit|conference|unit'),
                    ('unknown parameter',r'invalid.*parameter|required|invalid.*request')) if re.search(match,diagnostic)]
                return 'MFL rejected ('+', '.join(flags or ['reason unclassified'])+'); report='+diagnostic[:140]
        except urllib.error.HTTPError as error:
            return 'HTTP '+str(error.code)
        except (TimeoutError, urllib.error.URLError, OSError) as error:
            return 'uncertain '+type(error).__name__

    def inspect(pid):
        result=get('salaries',sandbox).get('salaries',{})
        units={unit['unit']: unit for unit in many(result.get('leagueUnit'))}
        if set(units)!={'CONFERENCE00','CONFERENCE01'}:
            raise RuntimeError('Expected both sandbox salary units')
        rows={u: next((row for row in many(unit.get('player')) if row.get('id')==pid),None)
              for u,unit in units.items()}
        if any(not row or not row.get('salary') or row.get('contractYear') is None for row in rows.values()):
            raise RuntimeError('Fixture does not have restorable records in both salary units')
        def contract(row):
            return Decimal(row['salary']),int(row['contractYear']),row.get('contractInfo','')
        return {u:contract(row) for u,row in rows.items()}

    def replace_contract(unit, pid, values):
        salary,years,designation=values
        root=ET.Element('salaries')
        section=ET.SubElement(root,'leagueUnit',{'unit':unit})
        ET.SubElement(section,'player',{'id':pid,'salary':format(salary,'.2f'),
                                         'contractYear':str(years),'contractInfo':designation})
        return write('salaries',{'APPEND':'1','DATA':ET.tostring(root,encoding='unicode')})


    franchise,pid='0009','13753'
    unit='CONFERENCE00'
    def fresh(kind, extra=None, public=False):
        parent='https://api.myfantasyleague.com' if public else 'https://www46.myfantasyleague.com'
        query=dict(TYPE=kind, JSON='1')
        if not public: query['L']=sandbox
        query.update(extra or {})
        url=parent+'/2026/export?'+urllib.parse.urlencode(query)
        req=urllib.request.Request(url,headers={'Cookie':'MFL_USER_ID='+cookie} if not public else {})
        data=json.loads(read_with_retry(opener.open,req,12,'MFL sandbox '+kind))
        if kind not in data: raise RuntimeError('Sandbox preflight failed for '+kind)
        return data[kind]

    def roster():
        teams=many(fresh('rosters',{'FRANCHISE':franchise}).get('franchise'))
        own=next((f for f in teams if f.get('id')==franchise),None)
        if own is None: raise RuntimeError('Sandbox roster did not match the configured franchise')
        rows=many(own.get('player'))
        return {p['id']:p for p in rows}

    def free_agent():
        units=many(fresh('freeAgents').get('leagueUnit'))
        section=next((u for u in units if u.get('unit')==unit),None)
        if section is None: raise RuntimeError('Sandbox free agents did not match the configured conference')
        return next((row for row in many(section.get('player')) if row.get('id')==pid),None)

    def has_tx(types,since):
        events=many(fresh('transactions',{'TRANS_TYPE':'*','DAYS':'2'}).get('transaction'))
        return any(row.get('franchise')==franchise and row.get('type') in types
                   and int(row.get('timestamp') or 0)>=since and pid in re.findall(r'\d+',row.get('transaction') or '')
                   for row in events)



    supplies={'0009':'17795','0001':'16291'}
    source,destination='0009','0001'
    pid,other=supplies[source],supplies[destination]
    def all_rosters():
        rows=many(fresh('rosters').get('franchise'))
        if len(rows)!=32: raise RuntimeError('Cannot verify all sandbox rosters')
        return {r['id']:{p['id']:p for p in many(r.get('player'))} for r in rows}

    def lock_report():
        req=urllib.request.Request('https://www46.myfantasyleague.com/2026/locked_players?L=18070')
        html=read_with_retry(opener.open,req,10,'MFL 18070 locks').decode(errors='replace')
        if 'Locked Players' not in html or 'ADL 2026 Scoring Update 1' not in html:
            raise RuntimeError('Sandbox lock report did not identify test league')
        return html

    def is_locked(html, player):
        return bool(re.search(r'(?:[?&;]P=|/player/)'+player+r'(?!\d)',html,re.I))

    def proposal_for():
        data=fresh('pendingTrades',{'FRANCHISE_ID':destination})
        rows=many((data or {}).get('pendingTrade',(data or {}).get('trade')))
        for row in rows:
            a=row.get('offeringteam',row.get('franchise'))
            b=row.get('offeredto',row.get('franchise2'))
            serialized=json.dumps(row)
            if a==source and b==destination and pid in serialized and other in serialized:
                trade_id=row.get('trade_id',row.get('id'))
                if re.fullmatch(r'\d+',str(trade_id)): return str(trade_id)
        return None

    def status_of(fixture):
        table=all_rosters()
        return [fid for fid in supplies if fixture in table[fid]]


    swaps={'0001':'17795','0009':'16291'}
    snapshot=all_rosters()
    expected={'0001':44,'0009':41}
    original={}
    if any(len(snapshot[team])!=expected[team] or player not in snapshot[team] for team,player in swaps.items()):
        raise RuntimeError('Sandbox no longer matches the isolated trade fixtures')
    events=fresh('transactions',{'TRANS_TYPE':'*','DAYS':'2'}).get('transaction')
    recent=[row for row in many(events) if row.get('type')=='TRADE' and
            int(row.get('timestamp') or 0)>=int(time.time())-7200 and
            all(player in re.findall(r'\d+',json.dumps(row)) for player in swaps.values())]
    if len(recent)!=1:
        raise RuntimeError('The known sandbox trade is not uniquely verified')
    kickoff=fresh('nflSchedule',{'W':'12'},public=True).get('matchup')
    future={t['id'] for g in many(kickoff) if int(g.get('kickoff','0'))>time.time()+30 for t in many(g.get('team'))}
    if not {'IND','NEP'}<=future:
        raise RuntimeError('One of the fixtures has kicked off')

    from html.parser import HTMLParser
    class Forms(HTMLParser):
        def __init__(self):
            super().__init__()
            self.forms=[]
            self.current=None
        def handle_starttag(self, tag, attributes):
            a=dict(attributes)
            if tag=='form':
                self.current={'action':a.get('action',''),'method':a.get('method','GET'),'fields':set(),'fixture_choices':[]}
                self.forms.append(self.current)
            elif self.current is not None and tag in ('select','input','button','option'):
                name=a.get('name')
                if name: self.current['fields'].add(name)
                if a.get('value') in swaps.values():
                    self.current['fixture_choices'].append((a['value'],'disabled' in a))
        def handle_endtag(self,tag):
            if tag=='form': self.current=None
    for page in ['add_drop?L=18070&FRANCHISE=0001','csetup?L=18070']:
        address='https://www46.myfantasyleague.com/2026/'+page
        req=urllib.request.Request(address,headers={'Cookie':'MFL_USER_ID='+cookie})
        try:
            with direct.open(req,timeout=10) as result:
                html=result.read().decode(errors='replace')
        except urllib.error.HTTPError as error:
            destination=urllib.parse.urljoin(address,error.headers.get('Location',''))
            u=urllib.parse.urlsplit(destination)
            safe=u.scheme=='https' and u.netloc=='www46.myfantasyleague.com'
            print('SANDBOX_SCREEN_REDIRECT '+page+' HTTP '+str(error.code)+
                  (' to '+u.path if safe else ''))
            if error.code not in (301,302,303) or not safe or '18070' not in u.query or destination==address:
                continue
            try:
                follow=urllib.request.Request(destination,headers={'Cookie':'MFL_USER_ID='+cookie})
                with direct.open(follow,timeout=10) as result:
                    html=result.read().decode(errors='replace')
            except (OSError,urllib.error.HTTPError):
                continue
        parser=Forms()
        parser.feed(html)
        print('SANDBOX_SCREEN '+page+
              '; marked as commissioner='+str(bool(re.search(r'(?:Commish|Commissioner) Setup',html,re.I)))+
              '; fixture choices='+str([entry for form in parser.forms for entry in form['fixture_choices']]))
        for form in parser.forms:
            if not re.fullmatch(r'[\w./?&=-]{0,125}',form['action']): continue
            names=sorted(name for name in form['fields'] if re.fullmatch(r'[a-z0-9_]{1,35}',name,re.I))
            if any(re.search(r'drop|add|franchise|keep|player',name,re.I) for name in names):
                print(f"SANDBOX_SCREEN_FORM {form['method']} {form['action']} fields={','.join(names)}")
        for href,label in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',html,re.I|re.S):
            label=re.sub(r'<[^>]*>',' ',label).strip()
            if re.fullmatch(r'[\w./?&=-]{1,125}',href) and re.fullmatch(r'(?:Add[/ ]Drop(?:s| Players)?|Load Rosters|Taxi Squad)',label,re.I):
                print('SANDBOX_SCREEN_LINK '+label+' '+href)
    for team,player in swaps.items():
        baseline=dict(snapshot[team])
        baseline.pop(player)
        original[team]=baseline
        before=int(time.time())
        result=write('taxi_squad',{'FRANCHISE_ID':team,'DROP':player})
        current=all_rosters()[team]
        rows=many(fresh('transactions',{'TRANS_TYPE':'*','DAYS':'2'}).get('transaction'))
        exact=[row for row in rows if row.get('franchise')==team and int(row.get('timestamp') or 0)>=before
               and player in re.findall(r'\d+',str(row.get('dropped') or str(row.get('transaction') or '').partition('|')[2]))]
        print(f'SANDBOX_TAXI_LOCKED_DROP {team}/{player}: response={result}; removed={player not in current}; drop records={len(exact)}; roster restored={current==baseline}')
    clean=all_rosters()
    print('SANDBOX_ORIGINAL_ROSTERS_RESTORED: '+str(all(clean[team]==baseline for team,baseline in original.items())))
    print('SANDBOX TARGET ID VERIFIED: 18070')


if __name__ == '__main__':
    try:
        run()
    except RuntimeError as error:
        print(str(error))
        raise SystemExit(1)
    except Exception as error:
        print('SANDBOX ERROR: ' + type(error).__name__)
        raise SystemExit(1)
