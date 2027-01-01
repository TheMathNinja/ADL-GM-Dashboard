"""Read MFL using existing Actions secrets; publish CHI trade snapshots and temporary refresh sessions to the owner-private Site.

No local snapshots, workflow artifacts, credentials or raw responses are logged.
"""
if __package__:
    from .mfl_budget import guarded_open, CoordinationError
else:
    from mfl_budget import guarded_open, CoordinationError
import datetime
import http.cookiejar
import http.client
import json
import os
import sys
import ssl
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

def adl_contact_audit_summary(league, renewal_key):
    import hashlib
    import hmac
    import re
    franchises=many(league.get('franchises',{}).get('franchise'))
    if str(league.get('id'))!='60206' or len(franchises)!=32:
        raise ValueError('Unexpected ADL franchise coverage')
    mailbox=re.compile(r'[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}', re.I)
    contacts={}
    for franchise in franchises:
        ident=franchise.get('id','')
        addresses=sorted({value.lower() for value in mailbox.findall(franchise.get('email') or '')})
        if not re.fullmatch(r'\d{4}',ident) or not addresses or ident in contacts:
            raise ValueError('Incomplete ADL franchise contact coverage')
        contacts[ident]=addresses
    canonical=json.dumps(contacts,sort_keys=True,separators=(',',':')).encode()
    fingerprint=hmac.new(bytes.fromhex(renewal_key),
        b'ADL League Office contact audit 60206\x00'+canonical,hashlib.sha256).hexdigest()
    return dict(fingerprint=fingerprint,count=sum(map(len,contacts.values())))


def publish_office_session(cookie, issued_at, get_export):
    renewal_key=os.environ.get('ADL_LEAGUE_OFFICE_RENEWAL_KEY')
    site_token=os.environ.get('ADL_LEAGUE_OFFICE_SITES_SERVICE_TOKEN')
    if not renewal_key:return
    if not site_token:raise RuntimeError('League Office renewal access is incomplete')
    opener=urllib.request.build_opener(NoOfficeRedirect())
    base=dict(league='60206',session=cookie,issuedAt=issued_at)

    def deliver(payload):
        request=urllib.request.Request(OFFICE_SITE+'/api/internal/mfl-session',
            data=json.dumps(payload).encode(),headers={
                'Content-Type':'application/json','Authorization':'Bearer '+renewal_key,
                'User-Agent': 'CHI-Team-Tools/2.0', 'OAI-Sites-Authorization':'Bearer '+site_token,
            },method='POST')
        response=json.loads(read_with_retry(opener.open,request,30,'Private League Office renewal'))
        if response.get('ok') is not True or not isinstance(response.get('expiresAt'),int):
            raise RuntimeError('Private League Office did not confirm renewal')
        return response

    result=deliver(base)
    print('ADL: private League Office commissioner session delivered.')
    if result.get('contactAuditDue') is True:
        try:
            league=get_export('league','60206').get('league',{})
            summary=adl_contact_audit_summary(league,renewal_key)
            confirmation=deliver(dict(base,contactAudit=summary))
            if confirmation.get('contactAuditDue') is True:
                raise RuntimeError('Private contact audit was not confirmed')
            print('ADL: daily MFL contact check complete for 32 franchises.')
        except (ValueError, RuntimeError, KeyError, TypeError):
            print('::warning::ADL daily MFL contact check incomplete. It will retry at the next renewal.')

class TemporaryExportFailure(RuntimeError):
    """Exhausted read-only MFL export. Never applies to a publication."""


def read_with_retry(open_fn,request,timeout,stage='HTTP request',*,recovery=False):
    read = request.get_method() == 'GET'
    delays = RETRY_DELAYS if read and not recovery else ()
    for attempt in range(len(delays)+1):
        try:
            with guarded_open(open_fn, request,timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            exc.close()
            if (exc.code not in (408,500,502,503,504,520,521,522,524)
                    or (exc.headers or {}).get('Retry-After') is not None):
                raise RuntimeError(stage+' returned HTTP '+str(exc.code)) from None
            reason='HTTP '+str(exc.code)
        except (OSError,http.client.IncompleteRead) as exc:
            cause=getattr(exc,'reason',exc)
            if isinstance(cause,ssl.SSLCertVerificationError):
                raise RuntimeError(stage+' certificate verification failed') from None
            reason=type(cause).__name__
        if attempt==len(delays):
            failure=TemporaryExportFailure if read else RuntimeError
            raise failure(f'{stage} failed after {attempt+1} attempts ({reason})') from None
        time.sleep(delays[attempt])


def refresh_leagues(refresh):
    deferred=[]
    for league,lid in [('ADL','60206'),('FAFL','22686')]:
        try:
            refresh(league,lid,False)
        except TemporaryExportFailure:
            print(league+': transient MFL export failure. Deferring read-only recovery.')
            deferred.append((league,lid))
    if deferred:
        time.sleep(45)
    failed=[]
    for league,lid in deferred:
        try:
            refresh(league,lid,True)
        except TemporaryExportFailure:
            failed.append(league)
    return failed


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

def owner_login(open_fn, login):
    try:
        return read_with_retry(open_fn, login, 30, 'MFL login')
    except CoordinationError as error:
        # urllib marks the original request before following a redirect.
        # Only a withheld first hop proves that no login was transmitted.
        if hasattr(login, 'redirect_dict') or str(error) not in (
                'MFL coordinator unavailable; request withheld',
                'MFL permit deadline exceeded; request withheld'):
            raise
        print('Owner login withheld before transmission. Waiting 65 seconds for a new permit.')
        time.sleep(65)
        return read_with_retry(open_fn, login, 30, 'MFL login')


def run():
    username=os.environ['MFL_USERNAME'].strip();password=os.environ['MFL_PASSWORD']
    token=os.environ['CHI_SITE_SERVICE_TOKEN']
    if not username or not password or not token:raise RuntimeError('Required GitHub secret is missing')
    jar=http.cookiejar.CookieJar()
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders=[('User-Agent',os.environ.get('MFL_USER_AGENT') or 'CHI-Team-Tools/1.0')]
    login=urllib.request.Request('https://api.myfantasyleague.com/2026/login',data=urllib.parse.urlencode({'USERNAME':username,'PASSWORD':password,'XML':'1'}).encode())
    login_body=owner_login(opener.open, login)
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
    def get(kind,league,recovery=False):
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
                result=json.loads(read_with_retry(opener.open,request,30,'MFL '+kind+' '+league,recovery=recovery))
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
    publication_errors = {}
    def refresh(league,lid,recovery):
        pending=get('pendingTrades',lid,recovery)
        raw=get('rosters',lid,recovery)
        node=pending['pendingTrades'] or {}
        trades=normalize_trades(node)
        roster=[]
        for f in many(raw['rosters'].get('franchise')):
            for p in many(f.get('player')):
                roster.append(dict(id=p['id'],franchise=f['id'],salary=number(p.get('salary')),years=number(p.get('contractYear')),contract=p.get('contractInfo',''),status=p.get('status','')))
        now=datetime.datetime.now(datetime.timezone.utc)
        # Session goes only to separate server-side storage; never to a browser or workflow log.
        session=dict(uid=cookie,seq=sequence or '',createdAt=now.isoformat(),expiresAt=(now+datetime.timedelta(hours=6)).isoformat())
        snapshot=dict(league=league,trades=trades,roster=roster,syncedAt=now.isoformat(),session=session)
        # A separate opener prevents MFL cookies from accompanying the Site upload.
        req=urllib.request.Request(SITE+'/api/trade-sync',data=json.dumps(snapshot,allow_nan=False).encode(),headers={'Content-Type':'application/json','User-Agent': 'CHI-Team-Tools/2.0', 'OAI-Sites-Authorization':'Bearer '+token},method='POST')
        # A failed POST may already have committed. Never replay it or let
        # its ambiguous outcome suppress the other league's scheduled work.
        try:
            result=json.loads(read_with_retry(urllib.request.urlopen,req,45,league+' private trade publication'))
        except (RuntimeError,ValueError,OSError) as exc:
            import re
            status=re.search(r'HTTP ([45][0-9]{2})\b',str(exc)) if type(exc) is RuntimeError else None
            publication_errors[league]='HTTP '+status[1] if status else 'no verified response'
            return
        if (not isinstance(result,dict) or result.get('ok') is not True or result.get('skipped')
                or result.get('league')!=league or type(result.get('trades')) is not int
                or type(result.get('roster')) is not int or result.get('trades')!=len(trades)
                or result.get('roster')!=len(roster)):
            publication_errors[league]='acknowledgement mismatch'
            return
        print(league+': private CHI trade snapshot updated.')

    failed=refresh_leagues(refresh)
    if os.environ.get('ADL_LEAGUE_OFFICE_VERIFY_TEST_LEAGUE') == 'true':
        get('pendingTrades','18070')
        print('ADL test league 18070: authenticated MFL access verified.')
    if 'ADL' not in failed and 'ADL' not in publication_errors:
        publish_office_session(verified_cookies['60206'],issued_at,get)
    issues=[league+' private trade publication unverified ('+reason+')' for league,reason in publication_errors.items()]
    if failed:
        issues.append('MFL export still unavailable after delayed recovery for '+', '.join(failed))
    if issues:
        raise RuntimeError('. '.join(issues))

if __name__=='__main__':
    try:run()
    except Exception as exc:
        # Network errors can include URLs. Do not print exception contents.
        reason=str(exc) if type(exc) is RuntimeError else type(exc).__name__
        print('CHI trade synchronization failed: '+reason+'. No private payload was logged.',file=sys.stderr)
        sys.exit(1)
