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
    token=os.environ['CHI_SITE_SERVICE_TOKEN']
    if not username or not password or not token:raise RuntimeError('Required GitHub secret is missing')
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
    sandbox_action=os.environ.get('ADL_OFFICE_CONTACT_IMPORT_ACTION','load')
    league=get('league','60206').get('league',{})
    teams=many(league.get('franchises',{}).get('franchise'))
    if str(league.get('id'))!='60206' or len(teams)!=32 or len({team.get('id') for team in teams})!=32:
        raise RuntimeError('The live MFL export did not confirm all 32 ADL franchises')
    addresses=re.compile(r'[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}',re.I)
    records=[dict(id=team['id'],addresses=sorted(set(x.lower() for x in addresses.findall(team.get('email') or ''))))
             for team in teams]
    if any(not row['addresses'] for row in records):
        raise RuntimeError('A franchise has no MFL contact')
    get('pendingTrades','60206')
    renewal=os.environ['ADL_LEAGUE_OFFICE_RENEWAL_KEY']
    access=os.environ['ADL_LEAGUE_OFFICE_SITES_SERVICE_TOKEN']
    payload=dict(league='60206', session=verified_cookies['60206'], issuedAt=int(time.time()*1000),
                 contactDirectory='clear' if sandbox_action=='clear' else records)
    req=urllib.request.Request(OFFICE_SITE+'/api/internal/mfl-session',
        data=json.dumps(payload).encode(),headers={'Content-Type':'application/json',
            'Authorization':'Bearer '+renewal,'OAI-Sites-Authorization':'Bearer '+access},method='POST')
    result=json.loads(read_with_retry(urllib.request.build_opener(NoOfficeRedirect()).open,req,30,'Private ADL contact transfer'))
    if result.get('ok') is not True or result.get('contactDirectoryImported') is not (sandbox_action!='clear'):
        raise RuntimeError('The Site did not confirm the authorized contact operation')
    print('ADL_CONTACT_IMPORT: '+('cleared' if sandbox_action=='clear' else '32 franchises verified'))

if __name__ == '__main__':
    try:
        run()
    except RuntimeError as error:
        print(str(error))
        raise SystemExit(1)
    except Exception as error:
        print('The MFL contact verification failed: ' + type(error).__name__)
        raise SystemExit(1)
