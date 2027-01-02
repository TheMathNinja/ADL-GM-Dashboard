"""Check historical price changes against a selected ADL player without provider requests."""
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
import shutil,sys
root=Path(__file__).resolve().parents[1]/'docs'
base='https://themathninja.github.io/ADL-GM-Dashboard/'
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=shutil.which('chromium'))
 for width,conf in ((1280,'AFC'),(390,'NFC')):
  page=browser.new_page(viewport={'width':width,'height':860})
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  def serve(route):
   url=route.request.url
   if not url.startswith(base):return route.abort()
   if '--live' in sys.argv:return route.continue_()
   name=urlsplit(url).path.split('ADL-GM-Dashboard/')[-1]
   path=(root/name).resolve()
   if path.is_dir():path=path/'index.html'
   if path.is_relative_to(root) and path.is_file():route.fulfill(path=str(path))
   else:route.abort()
  page.route('**/*',serve)
  page.goto(base+'ext/?player_id=15510&conference='+conf)
  slider=page.locator('.ext-week-slider input')
  slider.wait_for(timeout=14000)
  assert "Washington" in page.locator('#output').text_content()
  salary=page.locator('.new-sal').first
  initial=salary.text_content()
  assert slider.input_value()=='16' and initial=='$2.87m',initial
  slider.press('ArrowLeft')
  assert slider.input_value()=='15' and salary.text_content()=='$2.78m'
  assert 'Week 15' in page.locator('#output').text_content()
  slider.press('Home')
  assert slider.input_value()=='0' and 'oEXT' in page.locator('#output').text_content()
  slider.press('End')
  assert salary.text_content()==initial
  box=slider.bounding_box()
  page.mouse.move(box['x']+box['width']-10,box['y']+10)
  page.mouse.down()
  page.mouse.move(box['x']+box['width']/2,box['y']+10,steps=10)
  page.mouse.up()
  assert slider.input_value()=='8',slider.input_value()
  assert page.locator('.robust-season-row').count()==4
  assert page.locator('.pr-summary-section').count()==3
  if width<600:page.get_by_role('button',name='Results',exact=True).click()
  for sel in ('[data-points-year="2026"]','[data-salary-position]'):
   btn=page.locator('.pr-summary-row '+sel).first
   assert btn.get_attribute('data-points-week' if 'points' in sel else 'data-salary-week')=='8'
   btn.click()
   page.locator('#adl-rank-popover tbody tr').first.wait_for(timeout=4000)
   page.keyboard.press('Escape')
  if width<600:page.get_by_role('button',name='Inputs',exact=True).click()
  team=page.locator('select').first
  team.select_option('Free Agents')
  fee=page.get_by_label('Hypothetical current salary',exact=False)
  term=page.get_by_label('Hypothetical current contract years',exact=False)
  assert fee.input_value()=='' and not salary.count()
  fee.fill('-1')
  assert not salary.count()
  fee.fill('4.25')
  assert salary.count() and page.locator('details tbody tr').count()==5
  term.press('End')
  assert not salary.count() and term.input_value()=='6'
  term.press('Home')
  assert salary.count()
  picker=page.get_by_role('combobox',name='Player')
  picker.click()
  picker.press('ArrowDown')
  picker.press('Enter')
  assert fee.input_value()=='' and term.input_value()=='1'
  team.select_option('both')
  i=page.evaluate("()=>bank.weeks.findIndex(ws=>ws[8].option?.length>0)")
  if i>=0:
   page.locator('select').nth(1).select_option(str(i),force=True)
   box5=page.locator('.fifth-year-sim input')
   box5.check()
   assert salary.text_content()==page.evaluate("i=>'$'+bank.weeks[i][8].option[0].toFixed(2)+'m'",i)
   assert '5th year option' in page.locator('#output').text_content()
   box5.uncheck()
  # REFRESH
  if '--live' not in sys.argv:
   # Use a full synthetic roster and change just the NFC contract.
   page.goto(base+'ext/?player_id=15510&conference='+conf)
   slider.wait_for(timeout=16000)
   feed=page.evaluate("""async()=>{const d=await (await fetch('../team-tools/board.json')).json();
    return {league:'ADL',season:d.season,checkedAt:new Date().toISOString(),teams:d.comp.teams.map(t=>{
     const code=d.comp.brands.find(b=>b.franchise_name===t.franchise_name).franchise;
     return {id:t.franchise_id,players:d.quotes.filter(q=>q.team===code).map(q=>({
       id:q.id,salary:q.salary,years:q.years,contract:q.contract,
       ...(q.id==='15510'&&q.conference==='NFC'?{salary:2.78,years:3,contract:'2026 iEXT'}:{})
     }))}})}}""")
   page.route('https://mfl-live-refresh.fili-mikey.chatgpt.site/ext-rosters',lambda r:r.fulfill(json=feed,headers={'Access-Control-Allow-Origin':'https://themathninja.github.io'}))
   page.get_by_role('button',name='Refresh ADL Rosters',exact=True).click()
   page.locator('#status[data-state=live]').wait_for(state='attached',timeout=7000)
   assert page.locator('.contract-value').nth(1).text_content()==('3' if conf=='NFC' else '1')
   assert page.locator('.ext-years-slider input').get_attribute('max')==('3' if conf=='NFC' else '5')
   slider.press('ArrowLeft')
   assert slider.input_value()=='15'
  assert not errors,errors
  print(width,conf,'passed')
  page.close()
 browser.close()
