"""Exercise every ADL dashboard menu without network access."""
from pathlib import Path
import re
import shutil

from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1] / 'docs'
base = 'https://themathninja.github.io/ADL-GM-Dashboard/'
directory = (root / 'assets/gm-module-directory.js').read_text()
# A new link registered out of order in each group must be sorted everywhere.
directory = directory.replace("modules: [", "modules: [{label:'mock tool', slug:'mock-tool', leagues:['ADL']},")
requests = []


def menu_key(path):
    return re.findall(r'assets/gm-menu\.js\?v=[\w-]+', path.read_text())


# Compare cache keys before the offline route strips the query strings.
current = menu_key(root / 'index.html')
assert len(current) == 1
modules = sorted(root.glob('*/index.html'))
scripts = root.parent / 'scripts'
for path in [*modules, root.parent / 'app.R', scripts / 'bonus_template.html', scripts / 'templates/playoff_picture.html']:
    assert menu_key(path) == current, f'{path} must use {current[0]}'


def local(route):
    url = route.request.url.split('?')[0]
    if not url.startswith(base):
        return route.abort()
    path = root / url[len(base):]
    if path.name == 'gm-module-directory.js':
        requests.append(route.request.url)
        return route.fulfill(body=directory, content_type='text/javascript')
    if path.is_dir():
        path = path / 'index.html'
    if not path.is_file():
        return route.abort()
    route.fulfill(path=path)


with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'))
    page = browser.new_page()
    page.route('**/*', local)
    page.goto(base)
    page.locator('[data-gm-menu] summary').click()
    expect(page.locator('nav .gm-overview-link')).to_be_visible()
    groups = page.locator('.tool-group')
    expect(groups).not_to_have_count(0)
    expected = []
    tiles = {}
    for group in groups.all():
        title = group.locator('h2').inner_text()
        labels = group.locator('h3').all_text_contents()
        assert 'mock tool' in labels and labels == sorted(labels, key=str.casefold), labels
        assert 'Conditional Starts' not in labels
        if title == 'Team Management':
            assert 'War Room' in labels and 'League Office' in labels
        expect(page.locator(f'.gm-menu-section[aria-label="{title}"] a')).to_have_text(labels)
        expected.extend([title, *labels])
        tiles[title] = [(a.get_attribute('href'), a.locator('h3').text_content()) for a in group.locator('a.tool').all()]

    # The hosted dashboard interleaves native tabs and external links in the same order.
    page.set_content(f"""
      <ul class="dropdown-menu">
        <li><a class="gm-overview-link">GM Dashboard</a></li>
        <li><h6 class="dropdown-header">Team Management</h6></li>
        <li><a data-value="cap" href="#salary">Cap</a></li>
        <li><a data-value="comp">Comp</a></li>
        <li><a data-value="ext" class="active">EXT</a></li>
        <li><span data-gm-shiny-directory></span></li>
      </ul>
      <script src="{current[0]}"></script>
    """)
    expect(page.locator('.dropdown-menu li')).to_have_text(['GM Dashboard', *expected])
    expect(page.locator('.active')).to_have_text('EXT Calculator')
    expect(page.locator('[data-value=cap]')).to_have_attribute('href', '#salary')

    # Discover pages from disk and validate the full directory in both directions.
    pages = {base + path.parent.name + '/' for path in modules}
    registered = {url for group in tiles.values() for url, label in group
                  if url.startswith(base) and label != 'mock tool'}
    assert pages == registered, pages ^ registered
    for url in sorted(pages):
        page.goto(url, wait_until='domcontentloaded')
        page.locator('[data-gm-menu] summary').click()
        for title, items in tiles.items():
            labels = [label for href, label in items if href != url]
            links = page.locator(f'.gm-menu-section[aria-label="{title}"] a')
            expect(links).to_have_text(labels)
            expect(links.first).to_be_visible()
        print('PASS', url)

    # A Gameday tab left open during a release must discover a new module
    # when reopened, without changing HTML, clearing cache or duplicating links.
    page.clock.install()
    page.goto(base + 'gameday/')
    summary = page.locator('[data-gm-menu] summary')
    summary.click()
    management = page.locator('.gm-menu-section[aria-label="Team Management"] a')
    expect(management.first).to_be_visible()
    before = management.all_text_contents()
    summary.click()
    prior_url = requests[-1]
    directory = directory.replace("label:'mock tool'", "label:'A new tool'", 1)
    page.clock.fast_forward(61000)
    summary.click()
    expect(management).to_have_text(['A new tool', *[label for label in before if label != 'mock tool']])
    assert requests[-1] != prior_url
    browser.close()
    print('PASS: Dashboard tiles, module menus, hosted tabs and a long-running Gameday tab.')
