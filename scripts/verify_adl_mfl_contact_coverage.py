import json
import os
import urllib.error
import urllib.request

HOME='https://adl-league-office-review.fili-mikey.chatgpt.site'
KEY=os.environ['ADL_LEAGUE_OFFICE_SITES_SERVICE_TOKEN']

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def read(endpoint):
    request=urllib.request.Request(HOME+endpoint,headers={'OAI-Sites-Authorization':'Bearer '+KEY})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=20) as result:
            return result.status, json.load(result)
    except urllib.error.HTTPError as error:
        return error.code, {}

status,data=read('/api/state')
teams=data.get('teams') or []
if status!=200 or len(teams)!=32 or any('email' in team for team in teams):
    raise SystemExit('LIVE_GM_CHECK: franchise picker response could not be verified')
status,_=read('/api/roster')
if status!=401:
    raise SystemExit('LIVE_GM_CHECK: private roster did not require a GM session')
print('LIVE_GM_CHECK: all 32 franchises listed, roster requires franchise verification')

request=urllib.request.Request(HOME+'/api/codes',data=b'{"franchise":"0005"}',
    headers={'OAI-Sites-Authorization':'Bearer '+KEY,'Origin':HOME,'Content-Type':'application/json'},method='POST')
try:
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=25) as response:
        data=json.load(response)
        print('MAIL_SMOKE: accepted='+str(response.status==200 and bool(data.get('challenge'))))
except urllib.error.HTTPError as error:
    print('MAIL_SMOKE: HTTP '+str(error.code))
    raise SystemExit(1)
