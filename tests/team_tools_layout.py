"""Compare shared components with the original Shiny CSS at desktop and mobile widths."""
from pathlib import Path
import shutil
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
base='https://themathninja.github.io/ADL-GM-Dashboard/'
sizes=[320,360,390,400,480,600,640,641,768,1024,1366,1600]
assert (root/'www/pr-rank-popovers.css').read_bytes()==(root/'docs/ext/pr-rank-popovers.css').read_bytes()
for f in ('cap-manager.css','comp-tracker.css'):
    assert [line.rstrip() for line in (root/'www'/f).read_text().rstrip().splitlines()]==(root/'docs/team-tools'/f).read_text().splitlines()
app=(root/'app.R').read_text()
orig=app.split('tags$style(HTML("',1)[1].split('  "))',1)[0]
assert [l.strip() for l in orig.splitlines() if l.strip()]==[l.strip() for l in (root/'docs/team-tools/ext-source.css').read_text().splitlines() if l.strip()]
mast=app[app.index('.navbar:has(.gm-masthead)'):].split('.ext-mobile-mode{display:none}')[0]
errors=[]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=shutil.which('chromium'))
    page=b.new_page()
    reference=b.new_page()
    reference.set_content('<style>'+mast+'</style><div class="navbar"><div class="container-fluid"><div class="gm-masthead"><img><span class="gm-overline">ADL</span><span class="gm-module-title">EXT</span></div></div></div>')
    def serve(route):
        path=urlsplit(route.request.url).path.split('ADL-GM-Dashboard/')[-1]
        f=root/'docs'/path
        if route.request.url.endswith('/board.json'):f=root/'docs/team-tools/board.json'
        if f.is_dir(): f=f/'index.html'
        if f.is_file() and f.resolve().is_relative_to(root/'docs'):route.fulfill(path=str(f))
        else:route.abort()
    page.route('**/*',serve)
    def style(view,sel,fields):
        return view.locator(sel).first.evaluate('(e,keys)=>keys.map(k=>getComputedStyle(e)[k])',fields.split())
    for tool in ('ext','cap','comp'):
        page.goto(base+tool+'/')
        page.wait_for_selector('#output tbody tr',timeout=5000)
        for width in sizes:
            for v in (page,reference):v.set_viewport_size(dict(width=width,height=900))
            for x,y,props in [('header h1','.gm-module-title','fontFamily fontSize fontWeight lineHeight letterSpacing color'),('header .gm-overline','.gm-overline','fontFamily fontSize lineHeight fontWeight letterSpacing color'),('header img','.gm-masthead img','width height'),('header','.navbar','backgroundImage borderBottomColor borderBottomWidth'),('header','.container-fluid','paddingLeft paddingTop')]:
                a,c=style(page,x,props),style(reference,y,props)
                if a!=c:errors.append((tool,width,x,a,c))
            if page.evaluate('document.documentElement.scrollWidth>innerWidth || [...document.querySelectorAll("header h1, #output strong,.player-name,.comp-team-identity h2")].some(e=>e.clientWidth>0 && e.scrollWidth>e.clientWidth+1 && getComputedStyle(e).overflowX==="hidden")'):
                errors.append((tool,width,'overflow'))
        print(tool,len(sizes),'widths')
    b.close()
if errors:
    print('differences',len(errors))
    for key in set(i[2] for i in errors):print(next(i for i in errors if i[2]==key))
    raise SystemExit(1)
