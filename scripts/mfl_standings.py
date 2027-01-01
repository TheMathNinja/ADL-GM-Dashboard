"""Strict commissioner form adapter for previously verified MFL Bonus Games."""
import http.client
import http.cookiejar
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from mfl_budget import guarded_open
from write_mfl import HOSTS


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


@dataclass
class Editor:
    hidden: dict
    rows: dict
    selectors: dict
    weeks: dict

    def additions(self, week, values):
        body = dict(self.hidden, ASUBMIT='Adjust Standings')
        for fid, row in values.items():
            body['WEEK'+fid] = self.weeks[fid, week]
            for k in 'WLT':
                body[k+fid] = str(row[k] or '')
            body['EXP'+fid] = row['note']
        return body

    def removals(self, week, fids):
        body = dict(self.hidden, DSUBMIT='Delete Selected Standings Adjustments')
        for fid in fids:
            field, value = self.selectors[week, fid]
            body[field] = value
        return body


def parse(page, league_id):
    from bs4 import BeautifulSoup
    form, = BeautifulSoup(page, 'html.parser').select('form[name=sadj]')
    require(form['action']=='csetup' and form['method'].lower()=='post', 'Wrong MFL editor')
    inputs = {}
    for item in form.select('input[name]'):
        name = item['name']
        require(name not in inputs, 'Duplicate standings input')
        inputs[name] = item
    hidden = {k:t.get('value','') for k,t in inputs.items() if t.get('type')=='hidden'}
    require(hidden['LEAGUE_ID']==league_id and hidden['C']=='STANDADJ'
            and hidden['form_name']=='sadj' and hidden['input_expires']
            and set(hidden) <= {'LEAGUE_ID','C','form_name','input_expires','PREFIX'},
            'Unexpected MFL standings fields or league')
    require(inputs['ASUBMIT']['value']=='Adjust Standings'
            and inputs['DSUBMIT']['value']=='Delete Selected Standings Adjustments',
            'Unexpected adjustment controls')
    weeks = {}
    for i in range(1,33):
        fid = f'{i:04}'
        for prefix in ('W','L','T','EXP'):
            require(inputs[prefix+fid].get('type')=='text', 'Missing franchise control')
        select, = form.select('select[name=WEEK'+fid+']')
        for opt in select.select('option[value]'):
            text = opt['value']
            if text.isdigit():
                require((fid,int(text)) not in weeks, 'Repeated week selector')
                weeks[fid,int(text)] = text
    rows, selectors = {}, {}
    for tr in form.select('tr[id^=row_D_]'):
        match = re.fullmatch(r'row_(D_(\d+)_(\d{4}))', tr['id'])
        require(match, 'Invalid adjustment key')
        week, fid = key = int(match[2]), match[3]
        cells = [' '.join(t.get_text(' ', strip=True).split()) for t in tr.select('td')]
        require(key not in rows and int(cells[2])==week, 'Duplicate or misdated adjustment')
        check, = tr.select('input[type=checkbox]')
        require(check['name']==match[1] and not check.has_attr('checked'), 'Wrong removal control')
        selectors[key] = check['name'], check.get('value','on')
        row = dict(id=fid, week=week, W=0, L=0, T=0, note=cells[4])
        parts = [p.strip() for p in cells[3].split(',') if p.strip()]
        require(parts, 'Empty MFL record')
        for item in parts:
            part = re.fullmatch(r'([+-]?\d+) (Wins|Losses|Ties)', item)
            require(part, 'Unknown MFL record format')
            row[part[2][0]] += int(part[1])
        quarter = re.search(r'\bQ([1-4]) Bonus Game\b', row['note'])
        require(not quarter or int(quarter[1])*3==week, 'Misdated Bonus Game')
        rows[key] = row
    require(set(k for k in inputs if k.startswith('D_'))=={v[0] for v in selectors.values()},
            'Unrecognized adjustment selectors')
    return Editor(hidden, rows, selectors, weeks)


class Standings:
    def __init__(self, league, season):
        host, self.lid = HOSTS[league]
        self.base = f'https://{host}.myfantasyleague.com/{season}/'
        self.season = season
        self.client = None

    def login(self):
        jar = http.cookiejar.CookieJar()
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        data = urllib.parse.urlencode(dict(USERNAME=os.environ['MFL_USERNAME'],
                                           PASSWORD=os.environ['MFL_PASSWORD'], XML=1)).encode()
        with guarded_open(self.client.open, f'https://api.myfantasyleague.com/{self.season}/login',
                          data, timeout=30) as r:
            token = ET.fromstring(r.read()).get('MFL_USER_ID')
        require(token, 'Commissioner login failed')
        for c in list(jar):
            if c.name=='MFL_USER_ID':
                jar.clear(c.domain, c.path, c.name)
        jar.set_cookie(http.cookiejar.Cookie(
            0,'MFL_USER_ID',urllib.parse.quote(urllib.parse.unquote(token),safe=''),None,False,
            '.myfantasyleague.com',True,True,'/',True,True,None,True,None,None,{},False))
        self.request('logout?L='+self.lid+'&BECOME=0000')

    def request(self, path, body=None):
        data = urllib.parse.urlencode(body).encode() if body else None
        req = urllib.request.Request(self.base+path, data=data, headers={'Cache-Control':'no-cache'})
        with guarded_open(self.client.open, req, timeout=30) as response:
            return response.read().decode('utf-8')

    def read(self):
        for attempt in range(3):
            try:
                if self.client is None:
                    self.login()
                return parse(self.request('csetup?L='+self.lid+'&C=STANDADJ'), self.lid)
            except (OSError, http.client.HTTPException, ValueError, KeyError, ET.ParseError):
                if attempt==2:
                    raise
                self.client = None
                time.sleep(4)

    def submit(self, body):
        # A dropped connection can mean that MFL already accepted the POST.
        # Always get a fresh form and never replay the request on transport error.
        try:
            self.request('csetup', body)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            print('Uncertain MFL response, checking live rows:', type(exc).__name__, flush=True)
        time.sleep(3)
        return self.read()
