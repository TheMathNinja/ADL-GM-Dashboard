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
    for width in (390,1366):
        page.set_viewport_size(dict(width=width,height=920))
        page.goto(base+'cap/?team=CHI')
        tabs=page.get_by_role('tab')
        tabs.nth(1).click()
        initial=page.locator('.cap-roster-table').first.inner_text()
        tabs.nth(2).click()
        editor=page.locator('.cap-move-editor').first
        action=editor.locator('select').first
        action.wait_for(timeout=10000)
        for name in ['Extend','Drop','Trade Away','Trade For','Sign Player','Cash Trade']:
            action.select_option(name)
            if name=='Cash Trade':
                assert not editor.locator('button').count()
                editor.locator('input[type=checkbox]').check()
            editor.get_by_text('Add Transaction',exact=True).click(timeout=4000)
            assert page.locator('.cap-queue li').count()==1,name
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),name
            tabs.nth(1).click()
            assert page.locator('.cap-roster-table').first.is_visible()
            tabs.nth(2).click()
            page.locator('.cap-move-remove').click()
            tabs.nth(1).click()
            assert page.locator('.cap-roster-table').first.inner_text()==initial
            tabs.nth(2).click()
        tabs.first.click()
        page.get_by_text('Cap Space',exact=True).first.click()
        assert page.locator('.cap-history-chart svg').get_attribute('aria-label')=='Weekly cap space'
        assert not errors,errors
    b.close()
