from pathlib import Path
import json, shutil
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]/'docs'
base='https://themathninja.github.io/ADL-GM-Dashboard/'
data=json.loads((root/'team-tools/board.json').read_text())
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=shutil.which('chromium'))
    page=b.new_page(viewport=dict(width=390,height=840))
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):
        url=r.request.url
        name=urlsplit(url).path.split('ADL-GM-Dashboard/')[-1]
        f=root/name
        if url.endswith('/board.json'): f=root/'team-tools/board.json'
        if f.is_dir(): f=f/'index.html'
        if f.is_file() and f.resolve().is_relative_to(root): r.fulfill(path=str(f))
        else: r.abort()
    page.route('**/*',route)
    for tool in ['ext','comp','cap']:
        page.goto(base+tool+'/?conference=NFC&player_id=14247')
        if tool=='ext':
            page.get_by_role('button',name='Results',exact=True).click()
        page.wait_for_selector('#output tbody tr',timeout=5000)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        if tool=='ext':
            page.get_by_role('button',name='Inputs',exact=True).click()
            assert page.locator('.week-grid .slider-tick').count()==17
            assert page.locator('.week-current').inner_text().strip().startswith(str(data['week']))
            assert page.locator('.years-grid .slider-tick').count()==int(page.locator('.ext-years-slider input').get_attribute('max'))
            year=page.locator('.ext-years-slider input')
            if year.is_enabled():
                year.press('End')
                assert page.locator('.ext-years-slider .ext-bubble').inner_text()==year.get_attribute('max')
                year.press('Home')
                assert page.locator('.ext-years-slider .ext-bubble').inner_text()=='1'
            assert not page.locator('#output').is_visible()
            assert page.locator('select').first.input_value()=='MIN' and page.get_by_role('combobox',name='Player').input_value()=='Greenlaw, Dre SFO LB'
            page.get_by_role('button',name='Results',exact=True).click()
            for target, highlighted in [
                ('[data-points-metric="total"]','.rank-selected'),
                ('[data-points-metric="avg"]','.rank-selected'),
                ('[data-salary-position]','.selected-salary-pr')
            ]:
                trigger=page.locator(target).first
                trigger.hover(timeout=3000)
                panel=page.locator('#adl-rank-popover')
                panel.locator(highlighted).first.wait_for(timeout=3000)
                assert panel.locator('tbody tr').count()>10
                assert panel.locator('.rank-popover-title').inner_text()
                page.keyboard.press('Escape')
            for width in (390,1366):
                page.mouse.move(1,1)
                page.set_viewport_size(dict(width=width,height=840))
                for button in page.locator('.rank-popover-trigger').all():
                    button.focus()
                    assert button.get_attribute('aria-expanded')=='true',button.evaluate('el=>el.outerHTML')
                    assert page.locator('#adl-rank-popover tbody tr').count()>0
                    assert page.locator('#adl-rank-popover').evaluate('p=>p.getBoundingClientRect().right<=innerWidth')
                    page.keyboard.press('Escape')
            assert page.locator('header h1').inner_text()=='EXT Calculator'
            picker=page.get_by_role('combobox',name='Player')
            red='rgb(180, 35, 24)'
            color='e=>getComputedStyle(e).color'
            for width in (390,1366):
                page.set_viewport_size(dict(width=width,height=840))
                if width==390:page.get_by_role('button',name='Inputs',exact=True).click()
                if width==1366:
                    selected=picker.input_value()
                    page.get_by_role('button',name='Hide calculator inputs').click()
                    assert not picker.is_visible()
                    page.get_by_role('button',name='Show calculator inputs').click()
                    assert picker.input_value()==selected
                picker.click()
                menu=page.locator('#ext-choices')
                assert menu.is_visible() and menu.evaluate('e=>e.getBoundingClientRect().right<=innerWidth')
                assert picker.bounding_box()['height']==38
                assert menu.bounding_box()['height']==202
                assert picker.evaluate("e=>getComputedStyle(e).fontSize")=='16px'
                assert picker.evaluate("e=>getComputedStyle(e.parentElement,'::after').transform")!='none'
                assert menu.locator('.active').evaluate("e=>getComputedStyle(e).backgroundColor")=='rgb(35, 87, 137)'
                if width==1366:
                    assert picker.bounding_box()['width']==281 and picker.bounding_box()['x']==48
                rows=menu.locator('[role=option]')
                for row in rows.all():
                    q=data['quotes'][int(row.get_attribute('data-value'))]
                    assert q['team']=='MIN' and q['conference']=='NFC' and row.inner_text()==q['name']
                    assert (row.evaluate(color)==red)==q['note'].startswith('Ineligible')
                sample=rows.nth(1)
                name=sample.inner_text()
                sample.click()
                assert not menu.is_visible() and picker.input_value()==name
                assert picker.evaluate(color)==sample.evaluate(color)
                picker.click()
                picker.fill('greenlaw')
                picker.press('Enter')
                assert picker.input_value()=='Greenlaw, Dre SFO LB'
                picker.click()
                picker.fill('not a player')
                picker.press('Escape')
                assert picker.input_value()=='Greenlaw, Dre SFO LB'
            assert page.locator('.gm-conference-toggle span').all_text_contents()==['NFC','AFC']
            page.locator('select').first.select_option('both')
            for i in range(0,len(data['quotes']),37):
                q=data['quotes'][i]
                page.locator('select').nth(1).select_option(str(i),force=True)
                assert page.locator('details .scroll tbody tr td:last-child').all_text_contents()==['$%.2fM'%v[1] for v in q['prices']]
        else:
            for width in (390,1366):
                page.set_viewport_size(dict(width=width,height=844))
                for x in (data['teams'] if tool=='cap' else data['comp']['teams']):
                    if tool=='comp':
                        page.locator('.radio-inline span',has_text=x['conference']).click()
                    code=x['id'] if tool=='cap' else next(b['franchise'] for b in data['comp']['brands'] if b['franchise_name']==x['franchise_name'])
                    page.locator('select').first.select_option(code if tool=='cap' else x['franchise_id'])
                    page.wait_for_selector(f'#output[data-team="{code}"] tbody tr',timeout=4000)
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),(tool,width,code)
                    if tool=='cap':
                        assert page.locator('strong').last.inner_text()=='$%.2fM'%x['projection']['projected_rollover'],code
                        assert page.locator('.cap-equation').count()>=3
                        assert page.locator('.cap-ledger th[title]').count()==11
                        assert page.locator('.cap-history-chart svg circle').count()==x['projection']['weeks']
                        page.get_by_role('tab').nth(1).click()
                        assert page.locator('.cap-roster-table').first.is_visible()
                        page.get_by_role('tab').nth(2).click()
                        page.locator('.cap-scenario-controls[data-ready=true]').wait_for(timeout=6000)
                        assert page.locator('select').nth(1).locator('option').count()==6
                    else:
                        assert page.locator('tbody').first.locator('tr').count()==len(data['comp']['conferences'][x['conference']]['display'])
                        assert page.locator('.comp-team-identity h2').inner_text()==x['franchise_name']
                        assert page.locator('.comp-threshold').count()==3 and page.locator('.comp-ledger-footer').is_visible()
        print(tool,'passed')
    assert not errors,errors
    b.close()
