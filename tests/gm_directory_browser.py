"""Check alphabetical dashboard and menu order offline, including new modules."""
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1] / 'docs'
base = 'https://themathninja.github.io/ADL-GM-Dashboard/'
directory = (root / 'assets/gm-module-directory.js').read_text()
# Register a new link out of order in both groups to catch reliance on source order.
directory = directory.replace("modules: [", "modules: [{label:'mock tool', slug:'mock-tool', leagues:['ADL']},")


def local(route):
    url = route.request.url.split('?')[0]
    if not url.startswith(base):
        return route.abort()
    path = root / url[len(base):]
    if path.name == 'gm-module-directory.js':
        return route.fulfill(body=directory, content_type='text/javascript')
    route.fulfill(path=path / 'index.html' if path.is_dir() else path)


with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page()
    page.route('**/*', local)
    page.goto(base)
    page.locator('[data-gm-menu] summary').click()
    expect(page.locator('nav .gm-overview-link')).to_be_visible()
    groups = page.locator('.tool-group')
    expect(groups).not_to_have_count(0)
    expected = []
    for group in groups.all():
        title = group.locator('h2').inner_text()
        labels = group.locator('h3').all_text_contents()
        assert 'mock tool' in labels and labels == sorted(labels, key=str.casefold), labels
        assert 'Conditional Starts' not in labels
        if title == 'Team Management':
            assert 'War Room' in labels and 'League Office' in labels
        expect(page.locator(f'.gm-menu-section[aria-label="{title}"] a')).to_have_text(labels)
        expected.extend([title, *labels])

    # The hosted dashboard interleaves native tabs and external links in the same order.
    page.set_content("""
      <ul class="dropdown-menu">
        <li><a class="gm-overview-link">GM Dashboard</a></li>
        <li><h6 class="dropdown-header">Team Management</h6></li>
        <li><a data-value="cap" href="#salary">Cap</a></li>
        <li><a data-value="comp">Comp</a></li>
        <li><a data-value="ext" class="active">EXT</a></li>
        <li><span data-gm-shiny-directory></span></li>
      </ul>
      <script src="assets/gm-module-directory.js" data-gm-directory-league="ADL"></script>
    """)
    expect(page.locator('.dropdown-menu li')).to_have_text(['GM Dashboard', *expected])
    expect(page.locator('.active')).to_have_text('EXT Calculator')
    expect(page.locator('[data-value=cap]')).to_have_attribute('href', '#salary')
    browser.close()
    print('PASS: Dashboard tiles, navigation links and hosted tabs share alphabetical section order.')
