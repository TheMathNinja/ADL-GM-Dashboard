"""Preserve published outlook values and their matching Playoff pages."""
from pathlib import Path
from copy import deepcopy
import re
import json
import numpy as np
DESCRIPTIONS={
 'ADL':'All ADL forecasts use one Empirical-Bayes scoring model. Team strength combines 35% availability-adjusted Potential, 5% adjusted actual PPG, 50% projected Starter Strength and 10% projected Roster Strength, with reliability and uncertainty learned together. Player forecasts use public Fantasy Sharks Week 1 priors updated by actual performances, calibrated weekly Fantasy Sharks projections, opponent strength and availability. Weekly uncertainty reflects smooth asymmetric player scoring curves and availability risk in the expected legal lineup. Weekly scoring variation uses a Normal-inverse-Gaussian distribution learned from normalized scoring history beginning in 2018. Bonus Games, H2H, All-Play and playoff odds use the same simulated scores.',
 'FAFL':'Forecasts use the playoff engine’s scoring estimates and week-specific uncertainty about team strength. Quarterly simulations use Student-t scoring variation with 5 degrees of freedom; Reg Season simulations use Normal scoring variation. Bonus Games and Playoffs share these Bonus Game forecasts.'}

def observed_weeks(ids,s,p):
 result={}
 for week,(points,potential) in enumerate(zip(s,p),1):
  wins=(points[:,None]>points[None,:]).sum(1);ties=(points[:,None]==points[None,:]).sum(1)-1;ap=wins+.5*ties;rank=np.argsort(np.lexsort((-potential,-points,-ap)))+1;rows=[]
  for i,team in enumerate(ids):
   equal=(ap==ap[i])&(points==points[i])&(potential==potential[i]);rows.append(dict(id=team,points=float(points[i]),potential=float(potential[i]),record=f'{int(wins[i])}-{int(31-wins[i]-ties[i])}-{int(ties[i])}',ap=float(ap[i]),rank=int(rank[i]),tied=bool(equal.sum()>1)))
  result[str(week)]=rows
 return result

def merge_outlooks(payload,previous):
 """Older published weeks are immutable; the active week may be refreshed."""
 if previous and int(previous['season'])==int(payload['season']):
  if int(previous['through_week'])>int(payload['through_week']):raise ValueError('Refusing to roll published outlooks backwards')
  for w in range(1,int(payload['through_week'])):
   key=str(w)
   if key not in previous['weeks'] or previous.get('outlooks',{}).get(key,{}).get('kind')=='reconstructed':continue
   for section in ['weeks','cutoffs','models','observations','outlooks']:
    if key in previous.get(section,{}):payload.setdefault(section,{})[key]=deepcopy(previous[section][key])
 return payload



def refresh_playoff_navigation(page,latest,selected_value):
 """Use the latest week list while keeping the archived page selected."""
 import re
 nav_pattern=re.compile(r'<div class="[^"]*outlook-nav[^"]*">.*?</div>',re.I|re.S)
 latest_match=nav_pattern.search(latest);page_match=nav_pattern.search(page)
 if latest_match is None or page_match is None:return page
 nav=re.sub(r'\s+selected(?:=(?:"selected"|\'selected\'|selected))?','',latest_match.group(0),flags=re.I)
 option_pattern=re.compile(r'(<option\b(?=[^>]*\bvalue=["\']'+re.escape(selected_value)+r'["\'])[^>]*)(>)',re.I)
 nav,count=option_pattern.subn(lambda m:m.group(1)+' selected'+m.group(2),nav,count=1)
 if count!=1:raise ValueError('Latest Playoff navigation is missing '+selected_value)
 return page[:page_match.start()]+nav+page[page_match.end():]
def playoff_assets(page, *, archive):
 # The frozen copy lives two directories deeper than the Playoff page.
 prefix = '../../../assets/' if archive else '../assets/'
 # Paths in inline scripts, frame URLs and week selectors resolve from the archive.
 directory = '../../../playoff-picture/' if archive else ''
 page = re.sub(r'''(["'])(?:\.\./\.\./\.\./playoff-picture/)?((?:index|bracket(?:-week-\d+)?|week-\d+(?:-pregame|-live)?|ADL_\d{4}_W\d+_[a-z_]+)\.(?:html|csv|json))(?=[?"'#])''',lambda m:m[1]+directory+m[2],page)
 page = re.sub(r'''(["'])(?:\.\./){1,3}(model\.html)(?=["'?#])''',lambda m:m[1]+('../../../' if archive else '../')+m[2],page)
 return re.sub(r'''((?:src|href)=["'])(?:\.\./){1,3}assets/''',lambda m:m[1]+prefix,page)

def preserve_playoff_pages(root,out,payload):
 """Keep each forecast frozen while updating every page's week navigation."""
 season=int(payload['season']);last=int(payload['through_week']);archive=out/'outlooks'/str(season);archive.mkdir(parents=True,exist_ok=True)
 current=root/'docs/playoff-picture'/'index.html'
 if not current.exists():raise ValueError('Missing current Playoff page')
 latest=current.read_text(encoding='utf8')
 for w in range(1,last+1):
  saved=archive/f'through-week-{w:02}-playoffs.html'
  target=root/'docs/playoff-picture'/('index.html' if w==last else f'ADL_{season}_W{w+1:02}_playoff_and_draft_forecast.html' if payload['league']=='ADL' else f'week-{w+1:02}.html')
  if w<last:
   if payload['outlooks'][str(w)].get('kind')=='reconstructed':
    if not target.exists():raise ValueError('Missing reconstructed Playoff page')
    archived=target.read_text(encoding='utf8')
   else:
    if not saved.exists():raise ValueError(f'Missing archived Playoff outlook: {saved}')
    archived=saved.read_text(encoding='utf8')
   refreshed=refresh_playoff_navigation(playoff_assets(archived,archive=False),latest,target.name)
   target.write_text(refreshed,encoding='utf8')
   saved.write_text(playoff_assets(refreshed,archive=True),encoding='utf8')
  else:saved.write_text(playoff_assets(latest,archive=True),encoding='utf8')
 for w in range(1,last+1):
  key=str(w);packet={name:payload[name][key] for name in ['weeks','cutoffs','models','observations','outlooks']};packet.update(league=payload['league'],season=season,through_week=w)
  (archive/f'through-week-{w:02}.json').write_text(json.dumps(packet,indent=2,allow_nan=False),encoding='utf8')

