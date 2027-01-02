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
  assert not errors,errors
  print(width,conf,'passed')
  page.close()
 browser.close()
