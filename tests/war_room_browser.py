"""Exercise the ADL Pages module without network access or a running Shiny app."""
import json
import re
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1] / 'docs'
feed = json.loads((root / 'war-room/snapshot.json').read_text())
feed.pop('nflRoundStarts')  # MFL supplies only the within-round pick.
# An older live feed must retain the snapshot's colleges.
for rookie in feed['players']:
    rookie.pop('school', None)
first = feed['results']['NFC'][0]
player = next(p for p in feed['players'] if p['id'] == first['player'])

def check_origins(page, picks):
    origins = [pick['origin'] for pick in picks]
    cells = page.locator('#wr-order td:nth-child(4)')
    expect(cells).to_have_text(['' if o == 'Own' else o.removeprefix('via ') for o in origins])
    labels = ['Traded from ' + o[4:] for o in origins if o.startswith('via ')]
    icons = cells.get_by_role('img')
    expect(icons).to_have_count(len(labels))
    logos = {t['code']: t['logo'] for t in feed['teams'].values()}
    expected = [logos[o[4:]] for o in origins if o.startswith('via ')]
    assert cells.locator('svg + .wr-club img').evaluate_all('images => images.map(i => i.src)') == expected
    assert icons.evaluate_all("icons => icons.map(icon => icon.getAttribute('aria-label'))") == labels
    assert cells.locator('button').evaluate_all("buttons => buttons.map(b => b.dataset.club)") == [
        o[4:] for o in origins if o.startswith('via ')]


def wait_color(row):
    return row.locator('.wr-wait-bar i').evaluate("""chip => {
        const ctx = document.createElement('canvas').getContext('2d');
        ctx.fillStyle = getComputedStyle(chip).backgroundColor;
        ctx.fillRect(0, 0, 1, 1);
        return Array.from(ctx.getImageData(0, 0, 1, 1).data).slice(0, 3);
    }""")


def check_live_window(browser, base, route_request):
    # Replay real pick heights and timestamps with the two conferences at different slots.
    live = dict(feed, season=2027, results={}, serverTime=1809732000,
                clocks={c: dict(start=1809731900, limit=6000) for c in ('NFC', 'AFC')})
    page = browser.new_page()
    page.route('**/*', route_request)
    page.route(re.compile(r'\?tool=war-room-feed'), lambda route: route.fulfill(
        json=live, headers={'Access-Control-Allow-Origin': 'https://themathninja.github.io'}))
    box = page.locator('[aria-label="Draft order"]')

    def advance(conference, overall):
        live['results'][conference] = [
            p if i < overall else dict(p, player='', time=0)
            for i, p in enumerate(feed['results'][conference], 1)]

    def window(current, first):
        expect(page.locator('#wr-order .wr-next td').first).to_have_text(str(current))
        expect(page.locator('#wr-order tr')).to_have_count(96)
        # The first row must start below the sticky header and the seventh must fit fully.
        page.wait_for_function("""first => {
          const body = document.querySelector('#wr-order');
          const top = body.closest('table').querySelector('th').getBoundingClientRect().bottom;
          const bottom = body.closest('.wr-scroll').getBoundingClientRect().bottom;
          return Math.abs(body.rows[first-1].getBoundingClientRect().top - top) < 2 &&
                 Math.abs(body.rows[first+5].getBoundingClientRect().bottom - bottom) < 2;
        }""", arg=first, timeout=3000)

    page.clock.install(time='2027-05-04T13:00:00Z')
    advance('NFC', 45)
    advance('AFC', 17)
    page.goto(base + 'war-room/')
    window(45, 42)
    assert page.evaluate('window.scrollY') == 0
    for width in (375, 320, 1280):
        page.set_viewport_size({'width': width, 'height': 900})
        window(45, 42)
    advance('NFC', 46)
    page.click('#wr-refresh')
    window(46, 43)
    box.evaluate('el => el.scrollTop = 100')
    advance('NFC', 47)
    page.click('#wr-refresh')
    expect(page.locator('#wr-order .wr-next td').first).to_have_text('47')
    assert box.evaluate('el => el.scrollTop') == 100
    page.click('#wr-next')
    window(47, 44)
    page.click('[data-conf=AFC]')
    window(17, 14)
    page.select_option('#wr-round', '1')
    assert box.evaluate('el => el.scrollTop') == 0
    page.click('#wr-next')
    window(17, 14)
    for current, first in [(1, 1), (96, 90)]:
        advance('AFC', current)
        page.click('#wr-refresh')
        window(current, first)
    page.close()


with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(has_touch=True)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    base = 'https://themathninja.github.io/ADL-GM-Dashboard/'
    def route_request(route):
        url = route.request.url
        if '?tool=war-room-feed' in url:
            assert url.startswith(base + 'war-room/snapshot.json?')
            route.fulfill(json=feed)
        elif url == base + 'war-room/snapshot.json' and route.request.frame.page == globals().get('preview'):
            # Freeze the preview bootstrap before the simulated Dec 25 refresh.
            saved = json.loads((root / 'war-room/snapshot.json').read_text())
            saved['updated'] = {key: 1798177860 for key in saved['updated']}
            route.fulfill(json=saved)
        elif url.startswith(base):
            asset = root / url[len(base):].split('?')[0]
            route.fulfill(path=asset/'index.html' if asset.is_dir() else asset)
        else:
            route.abort()

    settled = browser.new_page()
    settled.clock.install(time='2027-01-10T15:00:00Z')
    reads = []
    def measure(route):
        if '?tool=war-room-feed' in route.request.url:
            reads.append(route.request.url)
        route_request(route)
    settled.route('**/*', measure)
    settled.goto(base + 'war-room/')
    expect(settled.locator('#wr-refresh')).to_be_enabled()
    expect(settled.locator('#wr-status')).to_contain_text('Saved')
    with settled.expect_response('**/snapshot.json'):
        settled.clock.fast_forward(301000)
    assert not reads, reads
    settled.locator('#wr-refresh').click()
    expect(settled.locator('#wr-status')).to_contain_text('Last updated')
    assert len(reads) == 1 and 'refresh=1' in reads[0]
    settled.close()
    check_live_window(browser, base, route_request)

    # The league countdown stays on 2027 even for an earlier board and a non-Eastern GM.
    preview = browser.new_page(timezone_id='America/Los_Angeles', viewport={'width': 320, 'height': 700})
    preview.route('**/*', route_request)
    preview.clock.install(time='2027-05-03T11:59:50Z')
    preview.clock.pause_at('2027-05-03T11:59:59Z')
    original_future = feed['updated']['future']
    feed['updated']['future'] = 1798177920  # Dec 25, 2026 at 05:52 UTC
    preview.goto(base + 'war-room/')
    expect(preview.locator('#wr-status')).to_have_text('Last updated: Dec 25, 12:52 AM ET')
    countdown = preview.locator('#wr-countdown')
    expect(countdown).to_have_text('1d 00h 00m 01s')
    expect(preview.locator('#wr-start')).to_have_text('May 4 at 8 a.m. ET')
    assert preview.locator('#wr-opening').evaluate('e => e.getBoundingClientRect().right <= innerWidth')
    preview.select_option('#wr-year', 'results')
    preview.locator('[data-conf=AFC]').dispatch_event('click')
    preview.clock.fast_forward(2000)
    expect(countdown).to_have_text('0d 23h 59m 59s')
    # Simulate a device running behind the server and verify the exact start boundary.
    feed['serverTime'] = 1809431999
    preview.locator('#wr-refresh').dispatch_event('click')
    expect(countdown).to_have_text('0d 00h 00m 01s')
    preview.clock.fast_forward(1000)
    expect(countdown).to_be_hidden()
    expect(preview.locator('#wr-start')).to_have_text('Started May 4 at 8 a.m. ET')
    preview.close()
    feed['updated']['future'] = original_future
    del feed['serverTime']

    page.clock.install(time='2027-02-02T12:00:00Z')
    selected = first['player']
    first['player'] = ''
    page.route('**/*', route_request)
    page.goto(base + 'war-room/')
    expect(page.locator('#wr-refresh')).to_be_enabled()
    expect(page.locator('#wr-warning')).to_be_hidden()
    expect(page.locator('#wr-draft h2').first).to_contain_text('ADL Draft Board')
    expect(page.locator('#wr-year option:checked')).to_have_text('2027')
    expect(page.locator('#wr-deal-season')).to_have_text('2027 NFC')
    expect(page.locator('#wr-deal-head')).to_be_hidden()
    expect(page.locator('#wr-deal-list')).to_be_empty()
    expect(page.locator('#season')).to_have_text('2027')
    position = page.locator('#wr-draft-position')
    expect(position).to_be_disabled()
    app = (root.parent / 'app.R').read_text()
    order = re.search(r'^position_order <- c\(([^)]+)\)', app, re.M).group(1)
    positions = ['All positions', *re.findall(r'"([A-Z]+)"', order)]
    expect(position.locator('option')).to_have_text(positions)
    mock = page.evaluate('window.ADL_MOCK_DRAFT')
    prospects = mock['players']
    pfn = [p for p in prospects if 'mockRank' in p]
    board = [p for p in prospects if 'rank' in p]
    assert len(pfn) >= 96 and mock['year'] == 2027 and len(board) >= 200
    assert len({(p['name'], p['school']) for p in prospects}) == len(prospects)
    assert len({p['rank'] for p in board}) == len(board)
    assert all(1 <= p['rank'] <= 350 and p['mentions'] > 0 for p in board)
    assert all(p['pos'] in positions[1:] for p in prospects)
    assert mock['source'] == 'https://www.profootballnetwork.com/nfl-draft-hq/mock-draft-index?tab=players&year=2027'
    assert mock['board']['source'] == 'https://nutshellsportz.com/nutshell-weighted-big-board.html'
    expect(page.locator('#wr-source')).to_have_attribute('href', mock['source'])
    sources = page.locator('#wr-consensus summary')
    expect(sources).to_have_text('Sources')
    expect(page.locator('#wr-board-source')).to_be_hidden()
    sources.click()
    expect(page.locator('#wr-board-source')).to_be_visible()
    expect(page.locator('#wr-consensus details a')).to_have_text(['Nutshell Sports','Pro Football Network','Draftanomics'])
    expect(page.locator('#wr-consensus details a').last).to_have_attribute('href', mock['tracker'])
    sources.click()
    expect(page.locator('#wr-board-source')).to_have_attribute('href', mock['board']['source'])
    expect(page.locator('#wr-consensus')).to_contain_text(f"{mock['mocks']} mocks in the last month")
    expect(page.locator('#wr-board th')).to_have_text(['Board Rk', 'Player', 'Mock Rk', 'Avg. pick', 'Mocks'])
    expect(page.locator('#wr-only')).to_be_hidden()
    assert pfn == sorted(pfn, key=lambda p: (p['avg'], -p['mocks'], p['name']))
    # The original PFN and Nutshell ranks retain gaps after eligibility filtering.
    assert [p['mockRank'] for p in pfn] == sorted({p['mockRank'] for p in pfn})
    assert len({p['espn'] for p in prospects if 'espn' in p}) == sum('espn' in p for p in prospects)
    expect(page.locator('#wr-excluded')).to_have_text(str(mock['excluded']))
    assert mock['tracker'] == 'https://draftanomics.com/declarations'
    for prospect in pfn:
        assert 1 <= prospect['mockRank'] and 2 <= prospect['mocks'] <= mock['mocks']
        assert 1 <= prospect['low'] <= prospect['avg'] <= prospect['high'] <= 300

    def verify_order(primary, other, reverse=False):
        ordered = sorted([p for p in prospects if primary in p], key=lambda p: p[primary], reverse=reverse)
        ordered += sorted([p for p in prospects if primary not in p], key=lambda p: p[other])
        direction = 'descending' if reverse else 'ascending'
        expect(page.locator(f'#wr-player-columns [aria-sort={direction}]')).to_have_attribute('data-col', primary)
        rendered = page.locator('#wr-players tr').evaluate_all("""rows => rows.map(r =>
            [r.cells[0].textContent, r.querySelector('strong').textContent, r.querySelector('small').textContent,
             r.cells[2].textContent, r.cells[3].textContent, r.cells[4].textContent])""")
        assert rendered == [[str(p.get('rank','—')), p['name'], p['school'], str(p.get('mockRank','—')),
                             f"{p['avg']:.1f}" if 'avg' in p else '—', str(p.get('mocks','—'))] for p in ordered]
    verify_order('rank', 'mockRank')
    page.locator('#wr-player-columns [data-ranking=rank]').press('Enter')
    verify_order('rank', 'mockRank', True)
    page.locator('[data-ranking=mockRank]').press('Space')
    verify_order('mockRank', 'rank')
    page.locator('[data-ranking=mockRank]').click()
    verify_order('mockRank', 'rank', True)
    page.locator('[data-ranking=mockRank]').click()
    verify_order('mockRank', 'rank')
    first_mock = pfn[0]
    expect(page.locator('#wr-players tr').first.locator('td').nth(3)).to_have_attribute(
        'title', f"PFN pick range · {first_mock['low']}–{first_mock['high']} across {first_mock['mocks']} mocks")
    page.locator('[data-ranking=rank]').click()
    prospects.sort(key=lambda p: (p.get('rank',9999),p.get('mockRank',9999)))
    bios = page.locator('#wr-players .wr-bio').all_text_contents()
    assert len(bios) == len(prospects)
    for bio, p in zip(bios, prospects):
        age = f"{p['ageTenths'][p['ageSource']]/10:.1f}" if 'age' in p else '—'
        assert bio.endswith(f"Age {age}")
        if 'height' in p and 'weight' in p:
            assert bio.startswith(f"{p['height']//12}′{p['height']%12}″ · {p['weight']} lb")
    flagged = [p for p in prospects if p.get('ageFlag')]
    notes = page.locator('#wr-players .wr-age-note')
    assert notes.locator('summary').all_text_contents() == [
        'Age disputed' if p['ageFlag'] == 'age' else 'Dates differ' for p in flagged]
    for p in prospects:
        if 'age' in p:
            assert p['ageSources'][p['ageSource']] == p['age']
    if flagged:
        notes.first.locator('summary').press('Enter')
        expect(notes.first.locator('div')).to_be_visible()
        for value in flagged[0]['ageTenths'].values():
            expect(notes.first.locator('div')).to_contain_text(f"{value/10:.1f}")
        notes.first.locator('summary').press('Enter')
        expect(notes.first.locator('div')).to_be_hidden()
    portraits = page.locator('#wr-players .wr-portrait img').evaluate_all(
        "imgs=>imgs.map(i=>[i.getAttribute('loading'),i.getAttribute('src')])")
    assert portraits == [['lazy', f"https://a.espncdn.com/combiner/i?img=/i/headshots/college-football/players/full/{p['espn']}.png&w=112&h=82"] for p in prospects if 'espn' in p]
    badges = page.locator('#wr-players small > img.wr-college:first-child')
    expect(page.locator('#wr-players small > img + span')).to_have_text([p['school'] for p in prospects])
    expect(page.locator('#wr-players strong + img')).to_have_count(0)
    assert badges.evaluate_all('imgs => imgs.map(i => i.title)') == [p['school'] for p in prospects]
    expect(page.locator('#wr-players img[title="Oklahoma State"]').first).to_have_attribute(
        'src', 'https://a.espncdn.com/i/teamlogos/ncaa/500/197.png')
    expect(page.locator('#wr-players img[title="Ohio State"]').first).to_have_attribute(
        'src', 'https://a.espncdn.com/i/teamlogos/ncaa/500/194.png')
    expect(page.locator('#wr-order .wr-college')).to_have_count(0)
    projected_positions = {p['pos'] for p in prospects}
    expect(page.locator('#wr-position option')).to_have_text(
        [positions[0]] + [p for p in positions if p in projected_positions])
    page.select_option('#wr-position', 'WR')
    wideouts = [str(p.get('rank', '—')) for p in prospects if p['pos'] == 'WR']
    expect(page.locator('#wr-players td:first-child')).to_have_text(wideouts)
    page.locator('[data-ranking=mockRank]').click()
    expect(page.locator('#wr-position')).to_have_value('WR')
    expect(page.locator('#wr-players tr')).to_have_count(len(wideouts))
    page.locator('[data-ranking=rank]').click()
    page.fill('#wr-search', 'no such prospect')
    expect(page.locator('#wr-players')).to_have_text('No matching prospects.')
    page.fill('#wr-search', '')
    page.select_option('#wr-position', '')
    expect(page.locator('#wr-future, #wr-capital')).to_have_count(0)
    menu = page.locator('#wr-holdings')
    years = menu.locator('tbody')
    for width in [320, 375, 390, 980, 1280]:
        page.set_viewport_size({'width': width, 'height': 720})
        page.wait_for_function('''() => {
            const pane = document.getElementById('wr-player-list');
            return pane.scrollWidth <= pane.clientWidth &&
                document.getElementById('wr-players').rows[5].getBoundingClientRect().bottom <=
                pane.getBoundingClientRect().bottom + 1;
        }''', timeout=3000)
    for width in [375, 980, 1280]:
        page.set_viewport_size({'width': width, 'height': 850})
        draft, listing, calculator = [page.locator(selector).bounding_box()
            for selector in ['#wr-draft .wr-panel:first-child', '#wr-board', '#wr-calculator']]
        footers = page.locator('#wr-draft .wr-scroll').evaluate_all("""lists => lists.map(list =>
            list.parentElement.getBoundingClientRect().bottom - list.getBoundingClientRect().bottom -
            parseFloat(getComputedStyle(list.parentElement).borderBottomWidth))""")
        assert footers == [17, 17 if width > 940 else 0], (width, footers)
        if width >= 980:
            assert draft['y'] == listing['y'] and draft['x'] + draft['width'] <= listing['x']
        else:
            assert draft['y'] + draft['height'] <= listing['y']
        assert calculator['y'] >= listing['y'] + listing['height']
        assert calculator['width'] >= listing['width']
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        page.locator('#wr-upcoming button').press('Enter')
        expect(menu).to_be_visible()
        expect(page.locator('#wr-holdings-close')).to_be_focused()
        assert menu.evaluate("""m => {
            const box = m.getBoundingClientRect();
            return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight;
        }""")
        page.keyboard.press('Escape')
        expect(page.locator('#wr-upcoming button')).to_be_focused()
    points_by_pick = page.evaluate('window.ADL_PICK_CHARTS.ADL')
    discounts = page.evaluate('window.ADL_FUTURE_PICK_CHARTS.ADL')
    means = [[(sum(slots) + 8) // 16 for slots in rounds] for rounds in discounts]
    for conference in ('AFC', 'NFC'):
        page.click(f'[data-conf={conference}]')
        picks = feed['future'][conference]
        check_origins(page, picks)
        expect(page.locator('#wr-note')).to_have_text('* Projected team.')
        codes = [t['code'] for t in feed['teams'].values() if t['conf'] == conference]
        assert len(codes) == 16
        expected = {}
        for code in codes:
            current = [points_by_pick[i] for i, pick in enumerate(picks) if pick['owner'] == code]
            following = [means[0][pick['round']-1] for pick in feed['rights']['2028'] if pick['owner'] == code]
            expected[code] = [current, following, means[1]]
        totals = {code:sum(map(sum, groups)) for code, groups in expected.items()}
        assert sum(sum(groups[0]) for groups in expected.values()) == sum(points_by_pick)
        actual = page.evaluate("""codes => codes.map(code => {
            document.querySelector('#wr-order [data-club="' + code + '"]').click();
            const text = key => document.getElementById('wr-holdings-' + key).textContent;
            const rows = [...document.querySelectorAll('#wr-holdings-table tbody')].map(body =>
                [body.dataset.year, body.querySelectorAll('td:first-child:not(:only-child)').length,
                 body.querySelector('th:last-child').textContent]);
            const result = [text('total'), text('rank'), rows];
            document.getElementById('wr-holdings-close').click();
            return result;
        })""", codes)
        for code, (total, rank, rows) in zip(codes, actual):
            assert total == f'{totals[code]:,} pts'
            assert rank == f'{conference} #{1 + sum(v > totals[code] for v in totals.values())} of 16'
            assert rows == [[str(2027+i), len(group), f'{sum(group):,}']
                            for i, group in enumerate(expected[code])]
        expect(page.locator('#wr-players tr')).to_have_count(len(prospects))
        expect(page.locator('#wr-summary img')).to_have_count(2)
        expect(page.locator('#wr-time')).to_have_text('Not started')
        expect(page.locator('#wr-on-clock')).to_contain_text(feed['future'][conference][0]['owner'])
        expect(page.locator('#wr-upcoming')).to_contain_text(feed['future'][conference][1]['owner'])
        expect(page.locator('#wr-last')).to_have_text('Selection')
        expect(page.locator('#wr-order td:last-child')).to_have_text(['—'] * 96)
        expect(page.locator('#wr-order time')).to_have_count(0)
    for code, accent, edge in [('CHI', '#c83803', 'rgb(11, 22, 42)'),
                               ('GBP', '#ffb612', 'rgb(32, 55, 49)'),
                               ('SEA', '#69be28', 'rgb(0, 34, 68)')]:
        cell = page.locator(f'#wr-order tr[data-owner={code}] td:first-child').first
        expect(cell).to_have_css('border-left-color', edge)
        assert cell.evaluate('''(td, accent) => {
            const sample = document.createElement('div');
            sample.style.backgroundColor = 'color-mix(in srgb, ' + accent + ' 14%, white)';
            document.body.append(sample);
            const matches = getComputedStyle(td).backgroundColor === getComputedStyle(sample).backgroundColor;
            sample.remove();
            return matches;
        }''', accent)
    origin = page.locator('#wr-order .wr-trade button').first
    origin.hover()
    origin_team = next(t for t in feed['teams'].values() if t['code'] == origin.get_attribute('data-club'))
    expect(page.locator('#wr-holdings-title')).to_have_text(origin_team['name'])
    expect(menu.locator('.wr-holdings-foot button, .wr-holdings-foot a')).to_have_count(0)
    page.mouse.move(0, 0)
    expect(menu).to_be_hidden()
    code = 'CHI'
    team = page.locator('#wr-order tr[data-owner=CHI] button[data-club=CHI]').first
    team.hover()
    expect(menu).to_be_visible()
    expect(years.nth(1)).to_contain_text('⇄ NYG')
    expect(years.last.locator('th').first).to_have_text('2029 · 5 picks')
    expect(page.locator('#wr-holdings-note')).to_be_hidden()
    expect(menu).not_to_contain_text('Projected')
    team.click()
    expect(menu).not_to_contain_text('Show CHI picks')
    page.click('#wr-holdings-close')
    expect(menu).to_be_hidden()
    expect(page.locator('#wr-team')).to_have_value('')
    page.select_option('#wr-team', code)
    expect(page.locator('#wr-team')).to_have_value(code)
    expect(page.locator('#wr-order tr')).to_have_count(sum(p['owner'] == code for p in feed['future']['NFC']))
    page.select_option('#wr-team', '')
    page.select_option('#wr-year', 'results')
    expect(page.locator('#wr-position option')).to_have_text(positions)
    expect(page.locator('#wr-consensus')).to_be_hidden()
    check_origins(page, feed['results']['NFC'])
    expect(page.locator('#season')).to_have_text('2026')
    assert page.locator('#wr-order tr').count() == 96
    assert '1.01' in page.inner_text('#wr-summary')
    expect(page.locator('#wr-wait-body')).to_contain_text('Waiting for the latest MFL report')
    selection = page.locator('#wr-order tr:first-child td:last-child > span')
    timestamp = page.locator('#wr-order tr:first-child time')
    expect(selection).to_have_text('—')
    expect(timestamp).to_have_count(0)
    page.locator('#wr-on-clock button').press('Enter')
    expect(years).to_have_count(3)
    expect(years.first).to_contain_text('2026')
    expect(years.last).to_contain_text('2028')
    expect(years.first.locator('td').nth(2)).to_have_text('1,000')
    page.keyboard.press('Escape')
    page.fill('#wr-search', player['name'])
    expect(page.locator('#wr-board h2')).to_contain_text('Draftable Players')
    expect(page.locator('#wr-board th')).to_have_text(['Rank', 'Player', 'NFL pick', 'NFC pick', 'AFC pick'])
    expect(badges.first).to_have_attribute('alt', '')
    expect(page.locator('#wr-players small img + span')).to_have_text('Indiana')
    expect(badges.first).to_have_attribute('src', 'https://a.espncdn.com/i/teamlogos/ncaa/500/84.png')
    # Mendoza is taken only in the AFC until the NFC's pick arrives on refresh.
    expect(page.locator('#wr-only')).not_to_be_checked()
    rookie_cells = page.locator('#wr-players td')
    expect(rookie_cells).to_have_text(['1', 'Fernando Mendoza LVR QB Indiana', '1 (1-1)', '—', '1.04 · LAC'])
    expect(rookie_cells.nth(1)).to_have_css('text-decoration-line', 'none')
    page.click('[data-conf=AFC]')
    expect(rookie_cells.nth(1)).to_have_css('text-decoration-line', 'line-through')
    expect(page.locator('#wr-player-columns [aria-current=true]')).to_have_text('AFC pick')
    page.check('#wr-only')
    expect(page.locator('#wr-players')).not_to_contain_text(player['name'])
    page.click('[data-conf=NFC]')
    expect(page.locator('#wr-player-columns [aria-current=true]')).to_have_text('NFC pick')
    expect(rookie_cells).to_have_text(['1', 'Fernando Mendoza LVR QB Indiana', '1 (1-1)', '—', '1.04 · LAC'])
    expect(rookie_cells.nth(1)).to_have_css('text-decoration-line', 'none')
    first['player'] = selected
    page.click('#wr-refresh')
    expect(page.locator('#wr-players')).not_to_contain_text(player['name'])
    expect(selection).to_have_text('Fernando Mendoza LVR QB')
    expect(selection.locator('strong')).to_have_text('Fernando Mendoza')
    expect(selection.locator('strong')).to_have_css('font-weight', '700')
    expect(selection.locator('.wr-details')).to_have_text('LVR QB')
    expect(selection.locator('.wr-details')).to_have_css('font-weight', '400')
    expect(page.locator('#wr-order .wr-club').first).to_have_css('font-weight', '400')
    expect(page.locator('#wr-order .wr-trade .wr-club').first).to_have_css('font-weight', '400')
    expect(timestamp).to_be_visible()
    expect(timestamp).to_have_text('Tue Apr 28 8:00:48 a.m. ET 2026')
    expect(timestamp).to_have_attribute('datetime', '2026-04-28T12:00:48.000Z')
    expect(page.locator('#wr-count')).to_have_text('Draft completed')
    expect(page.locator('#wr-summary')).to_be_hidden()
    waits = page.locator('#wr-wait-body')
    wait_rows = waits.locator('tbody tr')
    expect(page.locator('#wr-wait-season')).to_have_text('2026 NFC')
    expect(wait_rows).to_have_count(16)
    deals = page.locator('#wr-deal-list article')
    expect(deals).to_have_count(35)
    both_mixed = deals.filter(has_text='Romeo Doubs').filter(has_text='DK Metcalf')
    expect(both_mixed.locator('.wr-deal-side strong:last-child')).to_have_text(['—', '—'])
    expect(both_mixed.locator('.wr-outcomes')).not_to_contain_text('pts')
    expect(deals.first).to_contain_text('2026 5.09')
    expect(deals.first.locator('.wr-deal-side strong:last-child').first).to_have_text('12 pts')
    deals.first.locator('summary').click()
    expect(deals.first.locator('.wr-outcomes')).to_contain_text('NYG · Zavion Thomas CHI WR')
    expect(deals.first.locator('.wr-outcomes')).to_contain_text('discounted avg.')
    assert deals.locator('time').evaluate_all('times => times.every((t,i) => !i || times[i-1].dateTime >= t.dateTime)')
    for width in [320, 960, 1280]:
        page.set_viewport_size({'width': width, 'height': 850})
        board = page.locator('.wr-draft-stack > .wr-panel').first.bounding_box()
        report = page.locator('#wr-waits').bounding_box()
        assert board['x'] == report['x'] and board['width'] == report['width']
        assert report['y'] == board['y'] + board['height'] + 16
        assert 414 <= report['height'] <= 416
        deals_box = page.locator('#wr-deals').bounding_box()
        assert abs(deals_box['height'] - report['height']) < 1
        if width > 940:
            assert deals_box['y'] == report['y'] and deals_box['x'] > report['x']
        else:
            assert deals_box['y'] >= report['y'] + report['height']
        assert page.locator('#wr-deal-list').evaluate('e => e.clientWidth == e.scrollWidth && e.scrollHeight > e.clientHeight')
        assert waits.locator('table').evaluate_all("""tables => tables.length === 2 &&
            tables[0].offsetTop === tables[1].offsetTop &&
            tables.every(t => t.tBodies[0].rows.length === 8 && t.scrollWidth <= t.clientWidth + 1)""")
    expect(wait_rows.first.locator('a')).to_have_attribute('aria-label', 'Atlanta Falcons')
    expect(wait_rows.first.locator('a')).to_have_text('ATL')
    expect(wait_rows.first.locator('td:not(:first-child)')).to_have_text(['35 min', '5 min', '6'])
    dallas = wait_rows.filter(has=page.locator('abbr', has_text='DAL'))
    expect(dallas.locator('a')).to_have_attribute('href', 'https://www46.myfantasyleague.com/2026/options?L=60206&F=0001&O=01')
    expect(dallas.locator('td:not(:first-child)')).to_have_text(['1.4 hrs', '21 min', '4'])
    detroit = wait_rows.filter(has_text='DET')
    expect(detroit.locator('td:nth-child(2) .wr-wait-bar')).to_have_count(0)
    expect(detroit.locator('td:nth-child(2) .wr-duration')).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
    expect(detroit.locator('td:nth-child(3) .wr-wait-bar')).to_have_count(1)
    assert wait_color(detroit) == [242, 192, 34]
    waits.locator('[data-sort=average]').first.click()
    expect(wait_rows.first.locator('td:not(:first-child)')).to_have_text(['31.5 hrs', '3.9 hrs', '8'])
    page.click('[data-conf=AFC]')
    expect(page.locator('#wr-wait-season')).to_have_text('2026 AFC')
    expect(wait_rows.first.locator('a')).to_have_attribute('aria-label', 'Indianapolis Colts')
    expect(wait_rows.first.locator('td:not(:first-child)')).to_have_text(['9.4 hrs', '2.3 hrs', '4'])
    expect(deals).to_have_count(22)
    mixed = deals.filter(has_text='Chase Brown').filter(has_text='2026 1.06')
    expect(mixed.locator('.wr-deal-side strong:last-child')).to_have_text(['605 pts', '—'])
    expect(mixed.locator('.wr-outcomes small')).to_have_text(['605 pts', '—'])
    expect(mixed.locator('.wr-outcomes')).to_contain_text('2026 1.06')
    deals.first.locator('summary').click()
    expect(deals.first.locator('.wr-outcomes')).to_contain_text('KCC · Bud Clark SEA S')
    waits.locator('[data-sort=picks]').first.click()
    expect(wait_rows.first.locator('td').last).to_have_text('1')
    page.click('#wr-wait-toggle')
    expect(waits).to_be_hidden()
    page.click('#wr-wait-toggle')
    page.click('[data-conf=NFC]')
    page.locator('#wr-order button').first.press('Enter')
    expect(years).to_have_count(1)
    expect(menu.locator('thead th')).to_have_text(['Pick', 'Selection / Origin'])
    expect(years.first).to_contain_text('Fernando Mendoza LVR QB')
    spent = sum(points_by_pick[i] for i, pick in enumerate(feed['results']['NFC'])
                if pick['owner'] == first['owner'] and pick['player'] not in ('', '0000'))
    expect(page.locator('#wr-holdings-total')).to_have_text(f'{spent:,} pts')
    page.keyboard.press('Escape')
    page.uncheck('#wr-only')
    expect(rookie_cells).to_have_text(['1', 'Fernando Mendoza LVR QB Indiana', '1 (1-1)', '1.01 · SEA', '1.04 · LAC'])
    expect(rookie_cells.nth(1)).to_have_css('text-decoration-line', 'line-through')
    page.fill('#wr-search', '')
    for width in [320, 375, 960, 1280]:
        page.set_viewport_size({'width':width, 'height':850})
        assert page.locator('#wr-player-list').evaluate('el => el.scrollWidth <= el.clientWidth'), width
    board = page.locator('#wr-players')
    rows = board.locator('tr').all_text_contents()
    quarterbacks = [row for row in rows if ' QB' in row]
    page.select_option('#wr-position', 'QB')
    assert board.locator('tr').all_text_contents() == quarterbacks
    page.select_option('#wr-position', '')
    assert board.locator('tr').all_text_contents() == rows
    expect(board).to_contain_text('56 (2-24)')
    expect(board).to_contain_text('101 (4-1)')
    expect(board).to_contain_text('257 (7-41)')
    expect(board).to_contain_text('UDFA')
    assert page.locator('#wr-board p').count() == 0
    position.select_option('QB')
    expect(page.locator('#wr-position')).to_have_value('')
    assert board.locator('tr').all_text_contents() == rows
    page.select_option('#wr-round', '1')
    page.select_option('#wr-team', first['owner'])
    expect(selection).to_have_text('Fernando Mendoza LVR QB')
    page.click('#wr-refresh')
    expect(page.locator('#wr-refresh')).to_be_enabled()
    expect(position).to_have_value('QB')
    page.select_option('#wr-round', '')
    page.select_option('#wr-team', '')
    page.click('[data-conf=AFC]')
    expect(position).to_have_value('QB')
    expect(page.locator('#wr-order tr:first-child td:first-child')).to_have_text('4')
    expect(selection).to_have_text('Fernando Mendoza LVR QB')
    position.select_option('')
    check_origins(page, feed['results']['AFC'])
    expect(timestamp).to_have_text('Tue Apr 28 8:08:44 a.m. ET 2026')
    expect(page.locator('#wr-order tr').filter(has_text='Skipped').locator('time')).to_have_text(
        'Sun May 3 12:00:20 a.m. ET 2026')
    assert 'Skipped' in page.inner_text('#wr-order')
    position.select_option('WR')
    page.select_option('#wr-year', 'future')
    expect(page.locator('#wr-wait-season')).to_have_text('2026 AFC')
    expect(wait_rows).to_have_count(16)
    expect(page.locator('#wr-deal-season')).to_have_text('2027 AFC')
    expect(page.locator('#wr-deal-head')).to_be_hidden()
    expect(page.locator('#wr-deal-count')).to_be_empty()
    expect(page.locator('#wr-deal-list')).to_be_empty()
    expect(position).to_be_disabled()
    expect(position).to_have_value('')
    expect(page.locator('#wr-order tr')).to_have_count(96)
    expect(page.locator('#wr-capital')).to_have_count(0)
    assert 'Comp ·' in page.inner_text('#wr-order')
    expect(page.locator('#wr-trades')).to_be_visible()
    page.select_option('#wr-year', 'results')
    expect(deals).to_have_count(22)
    expect(page.locator('#wr-deal-head')).to_be_visible()
    expect(page.locator('#war-room [data-view]')).to_have_count(0)
    expect(page.locator('#wr-trades #wr-charts')).to_be_visible()
    expect(page.locator('#wr-basis')).to_have_count(0)
    expect(page.locator('#wr-charts svg')).to_have_count(1)
    expect(page.locator('#wr-charts polyline')).to_have_count(1)
    svg = page.locator('#wr-chart svg')
    x_labels = svg.locator('.x-axis text')
    expect(page.locator('#wr-charts select, #wr-charts .topline p')).to_have_count(0)
    expect(page.locator('#wr-chart button, #wr-charts [id^="zoom"]')).to_have_count(0)
    expect(page.locator('#wr-chart .numbers')).to_have_text(re.compile(r'^[0-9,]+ points$'))
    navy = 'rgb(24, 47, 73)'
    expect(svg.locator('polyline')).to_have_css('stroke', navy)
    expect(svg.locator('.marker circle')).to_have_css('fill', navy)
    assert svg.locator('polyline').get_attribute('stroke-dasharray') in (None, 'none')
    expect(page.locator('#wr-chart .numbers')).to_have_css('color', navy)
    expect(page.locator('#wr-charts .hint')).to_have_count(0)

    def check_full_chart():
        expect(x_labels).to_have_text(['1', '16', '32', '48', '64', '80', '96'])
        expect(svg.locator('.y-axis text')).to_have_text(['0', '200', '400', '600', '800', '1,000'])
        assert svg.locator('polyline').evaluate('line => line.points.length') == 96

    check_full_chart()
    page.locator('#pick').fill('1')
    check_full_chart()
    page.locator('#pick').fill('48')
    check_full_chart()
    # Verify that every visible point uses the same linear transformation.
    def check_linear():
        ticks = svg.locator('.y-axis text').evaluate_all(
            "ts => ts.map(t => [Number(t.textContent.replace(',', '')), Number(t.getAttribute('y')) - 4])")
        (low, bottom), (high, top) = ticks[0], ticks[-1]
        start = int(x_labels.first.text_content()) - 1
        line = svg.locator('polyline').evaluate('l => Array.from(l.points, p => p.y)')
        assert len(line) == int(x_labels.last.text_content()) - start
        for i, y in enumerate(line):
            value = prices[start + i]
            assert low <= value <= high
            assert abs(y - (bottom + (top - bottom) * (value - low) / (high - low))) < 0.01

    prices = page.evaluate('window.ADL_PICK_CHARTS.ADL')
    check_linear()
    # Hover previews without moving the selected pick or rescaling the chart.
    x = svg.locator('polyline').first.evaluate('line => line.points.getItem(75).x')
    svg.hover(position={'x': x, 'y': 60})
    expect(page.locator('#wr-chart .preview')).to_contain_text('Pick 76')
    expect(page.locator('#wr-chart .preview div')).to_have_text(f'{prices[75]} points')
    expect(page.locator('#wr-chart .numbers b')).to_have_text(str(prices[47]))
    expect(page.locator('#pick')).to_have_value('48')
    svg.click(position={'x': x, 'y': 60})
    expect(page.locator('#pick')).to_have_value('76')
    check_full_chart()
    check_linear()
    page.locator('#pick').fill('1')
    check_full_chart()
    check_linear()
    expect(page.locator('#wr-charts polyline')).to_have_count(1)
    expect(page.locator('#wr-charts h2')).to_have_text(['ADL Interactive Trade Chart', 'ADL Trade Chart'])
    expect(page.locator('#wr-all-values [role=tab]')).to_have_count(0)
    grid = page.locator('#pick-grid')
    picks = grid.locator('button')
    expect(picks).to_have_count(96)
    picks.last.click()
    expect(page.locator('#pick')).to_have_value('96')
    check_full_chart()
    check_linear()
    expect(page.locator('#wr-chart')).to_be_visible()
    expect(picks.locator('span')).to_have_text([str(i) for i in range(1, 97)])
    expect(picks.locator('b')).to_have_text([f'{value:,}' for value in prices])
    expect(picks.last).to_have_attribute('aria-current', 'true')
    check_full_chart()
    picks.last.press('ArrowLeft')
    expect(picks.nth(79)).to_be_focused()
    expect(page.locator('#pick')).to_have_value('80')
    for width, height in [(568, 320), (320, 568), (375, 667), (720, 680), (900, 660), (980, 700), (1280, 720)]:
        page.set_viewport_size({'width': width, 'height': height})
        chart = page.locator('#wr-chart .chart-body').bounding_box()
        table = grid.bounding_box()
        if width >= 900:
            assert chart['x'] + chart['width'] < table['x'], width
            assert abs(chart['y'] - table['y']) < 1 and abs(chart['height'] - table['height']) < 1, width
        else:
            assert chart['y'] + chart['height'] < table['y'], width
        check_full_chart()
        page.click('#find')
        expect(page.locator('#wr-all-values')).to_be_in_viewport(ratio=1)
        assert grid.evaluate("""grid => {
            const cols = Array.from(grid.children);
            return cols.length === 6 && cols.every((col, i) =>
                col.querySelectorAll('button').length === 16 &&
                col.offsetTop === cols[0].offsetTop && (!i || col.offsetLeft > cols[i-1].offsetLeft)) &&
                [grid, ...grid.querySelectorAll('button')].every(el =>
                    el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth);
        }"""), width
    # With Team stays on the dashboard class even when viewing a past draft.
    expect(page.locator('[data-mode=team]')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#wr-assets')).to_be_visible()
    expect(page.locator('#wr-ledgers input')).to_have_count(0)
    own, partner = page.locator('#wr-my-team'), page.locator('#wr-partner')
    expect(own).to_have_accessible_name('My Team')
    expect(partner).to_have_accessible_name('Trade Partner')
    expect(page.locator('.wr-ledger h3 b')).to_have_text(['I give', 'I get'])
    give_asset, get_asset = (page.locator(f'#wr-{side} .wr-asset') for side in ['give', 'get'])
    expect(give_asset.first).to_be_disabled()
    page.select_option('#wr-trade-conf', 'NFC')
    expect(page.locator('[data-conf=NFC]')).to_have_attribute('aria-pressed', 'true')
    expect(own.locator('option')).to_have_count(17)
    own.select_option('CHI')
    expect(partner.locator('option[value=CHI]')).to_have_js_property('disabled', True)
    partner.select_option('NYG')
    expect(own.locator('option[value=NYG]')).to_have_js_property('disabled', True)
    expect(give_asset.first.locator('optgroup')).to_have_count(3)
    expect(give_asset.first.locator('optgroup option')).to_have_count(sum(map(len, expected['CHI'])))
    expect(get_asset.first.locator('optgroup option')).to_have_count(sum(map(len, expected['NYG'])))
    expect(page.locator('#wr-capital-grid b')).to_have_text(
        ['Total', f"{totals['CHI']:,} pts", f"{totals['NYG']:,} pts"])
    expect(page.locator('#wr-capital-grid > div:has(small)')).to_have_text([
        f"{len(group)} {'pick' if len(group) == 1 else 'picks'} · {sum(group):,} pts"
        for year in range(3) for group in (expected['CHI'][year], expected['NYG'][year])])
    give_asset.first.select_option(label='2.05 · #21 (⇄ ATL)')
    expect(page.locator('#pick')).to_have_value('21')
    expect(give_asset.last.locator('option:disabled')).to_have_text(['2.05 · #21 (⇄ ATL)'])
    give_asset.last.select_option(label='2028 Rd 4 (⇄ NYG)')
    expect(page.locator('#wr-team-instructions')).to_contain_text(
        "For future picks, specify expected draft slot or use the round's average value.")
    expect(page.locator('#wr-discount')).to_have_count(0)
    give_slot = page.locator('#wr-give .wr-slot')
    expect(give_slot).to_have_value('')
    team_total = page.locator('#wr-give .wr-total span')
    expect(team_total).to_have_text(str(points_by_pick[20] + means[0][3]))
    give_slot.select_option('1')
    expect(team_total).to_have_text(str(points_by_pick[20] + discounts[0][3][0]))
    expect(page.locator('#pick')).to_have_value('54')
    get_asset.first.select_option(label='1.01 · #1')
    expect(page.locator('#wr-get .wr-total span')).to_have_text('1,000')
    expect(page.locator('#wr-get .wr-total small')).to_have_class('wr-positive')
    page.click('#wr-give .wr-add:not(.wr-add-future)')
    give_asset.last.select_option(label='2029 Rd 1 · CHI')
    page.locator('#wr-give .wr-slot').last.select_option('16')
    expect(team_total).to_have_text(str(points_by_pick[20] + discounts[0][3][0] + discounts[1][0][15]))
    page.locator('#wr-give .wr-remove').last.click()
    expect(give_asset).to_have_count(2)
    expect(page.locator('#wr-swap')).to_have_count(0)
    def check_order(*names):
        assert page.locator('#wr-ledgers > :visible').evaluate_all(
            'items => items.map(p => p.id)') == ['wr-' + name for name in names]
    def move_header(source, target):
        page.locator(f'#wr-{source} h3').drag_to(page.locator(f'#wr-{target} h3'))
    page.set_viewport_size({'width':1280, 'height':900})
    page.locator('#wr-calculator').scroll_into_view_if_needed()
    check_order('assets', 'give', 'get')
    move_header('assets', 'get')
    check_order('give', 'get', 'assets')
    move_header('get', 'give')
    check_order('get', 'give', 'assets')
    move_header('give', 'get')
    check_order('give', 'get', 'assets')
    page.locator('#wr-assets .wr-grip').press('ArrowLeft')
    check_order('give', 'assets', 'get')
    page.click('#wr-assets .wr-grip')
    page.click('#wr-assets .wr-positions button:first-child')
    check_order('assets', 'give', 'get')
    expect(partner).to_have_value('NYG')
    expect(own).to_have_value('CHI')
    expect(team_total).to_have_text(str(points_by_pick[20] + discounts[0][3][0]))
    expect(page.locator('#wr-get .wr-total span')).to_have_text('1,000')
    expect(give_slot).to_have_value('1')
    for width in [320, 375, 720, 800, 1000, 1081, 1280]:
        page.set_viewport_size({'width':width, 'height':850})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        assert page.locator('#wr-ledgers td, #wr-ledgers th, #wr-capital-grid').evaluate_all(
            'cells => cells.every(c => c.scrollWidth <= c.clientWidth + 1)'), width
        capital, outgoing, incoming = [page.locator(selector).bounding_box()
                                       for selector in ('#wr-assets', '#wr-give', '#wr-get')]
        if width >= 1000:
            assert capital['x'] < outgoing['x'] < incoming['x']
            assert capital['y'] == outgoing['y'] == incoming['y']
        elif width >= 720:
            assert capital['y'] < outgoing['y'] == incoming['y'] and outgoing['x'] < incoming['x']
        else:
            assert capital['y'] < outgoing['y'] < incoming['y']
    page.select_option('#wr-trade-conf', 'AFC')
    expect(own).to_have_value('')
    expect(own.locator('option[value=CHI]')).to_have_count(0)
    page.click('[data-conf=NFC]')
    expect(own).to_have_value('CHI')
    expect(give_slot).to_have_value('1')
    # Once the pick moves to a new owner, don't count it in the old team's package.
    moved = next(p for p in feed['rights']['2028'] if p['from'] == 'NYG' and p['round'] == 4)
    moved['owner'] = 'NYG'
    page.click('#wr-refresh')
    expect(page.locator('#wr-refresh')).to_be_enabled(timeout=20000)
    expect(page.locator('#wr-pick-error')).to_contain_text('no longer available')
    expect(team_total).to_have_text('—')
    expect(get_asset.last.locator('option').filter(has_text='2028 Rd 4 · NYG')).to_have_count(1)
    moved['owner'] = 'CHI'
    page.click('#wr-refresh')
    expect(page.locator('#wr-refresh')).to_be_enabled(timeout=20000)
    expect(page.locator('#wr-pick-error')).to_be_empty()
    expect(give_slot).to_have_value('1')
    page.click('[data-mode=free]')
    expect(page.locator('#wr-assets')).to_be_hidden()
    page.locator('#wr-give input').first.fill('42')
    page.click('[data-mode=team]')
    expect(give_slot).to_have_value('1')
    partner.select_option('ATL')
    expect(get_asset.first).to_have_value('')
    expect(give_slot).to_have_value('1')
    page.click('#wr-clear')
    expect(own).to_have_value('CHI')
    expect(team_total).to_have_text('0')
    page.click('[data-mode=free]')
    expect(page.locator('#wr-give input').first).to_have_value('42')
    page.click('#wr-clear')
    give = page.locator('#wr-give input')
    get = page.locator('#wr-get input')
    expect(page.locator('#wr-ledgers > section')).to_have_count(2)
    expect(page.get_by_text('Trade Summary', exact=True)).to_have_count(0)
    give_total = page.locator('#wr-give tfoot .wr-total td > span')
    get_total = page.locator('#wr-get tfoot .wr-total td > span')
    for cells in [give_total, get_total]:
        expect(cells).to_have_text(['0'])
        assert cells.evaluate_all('cells => cells.every(c => Number(getComputedStyle(c).fontWeight) >= 700)')
    expect(page.locator('#wr-comparison, .wr-results')).to_have_count(0)
    changes = page.locator('#wr-get .wr-total small')
    give_changes = page.locator('#wr-give .wr-total small')
    all_adl = changes.last

    def check_colors():
        colors = 'items => items.map(item => getComputedStyle(item).color)'
        assert give_changes.evaluate_all(colors) == changes.evaluate_all(colors)

    give.first.fill('24')
    give.last.fill('26')
    get.first.fill('23')
    get.last.fill('29')
    expect(all_adl).to_have_text('(-13 / -4.0%)')
    expect(give_changes.last).to_have_text('(+13 / +4.0%)')
    expect(all_adl).to_have_class('wr-negative')
    check_colors()
    page.click('#wr-clear')
    give.first.fill('2')
    get.first.fill('7')
    get.last.fill('13')
    expect(give_total).to_have_text(['794'])
    expect(get_total).to_have_text(['768'])
    expect(all_adl).to_have_text('(-26 / -3.3%)')
    move_header('get', 'give')
    check_order('get', 'give')
    expect(give_total).to_have_text(['794'])
    expect(get_total).to_have_text(['768'])
    expect(all_adl).to_have_text('(-26 / -3.3%)')
    page.locator('#wr-get .wr-grip').press('ArrowRight')
    check_order('give', 'get')
    page.click('#wr-clear')
    give.first.fill('7')
    give.last.fill('13')
    get.first.fill('2')
    expect(give_total).to_have_text(['768'])
    expect(get_total).to_have_text(['794'])
    expect(all_adl).to_have_text('(+26 / +3.3%)')
    expect(give_changes.last).to_have_text('(-26 / -3.3%)')
    expect(all_adl).to_have_class('wr-positive')
    check_colors()
    page.click('#wr-clear')
    give.first.fill('72')
    get.first.fill('73')
    expect(all_adl).to_have_text('(0 / 0.0%)')
    expect(give_changes.last).to_have_text('(0 / 0.0%)')
    check_colors()
    page.click('#wr-clear')
    for side in ['give', 'get']:
        expect(page.locator(f'#wr-{side} thead th')).to_have_text(['Pick', 'ADL points', ''])
    give.first.fill('2')
    expect(page.locator('#wr-give tbody tr').first.locator('td')).to_have_text(['', '794', '×'])
    get.first.fill('1')
    expect(page.locator('#wr-get tbody tr').first.locator('td')).to_have_text(['', '1,000', '×'])
    expect(give_total).to_have_text(['794'])
    expect(get_total).to_have_text(['1,000'])
    expect(changes).to_have_text(['(+206 / +20.6%)'])
    expect(give_changes).to_have_text(['(-206 / -20.6%)'])
    check_colors()
    expect(page.locator('#pick')).to_have_value('1')
    check_full_chart()
    check_linear()
    page.click('[data-conf=NFC]')
    page.click('#wr-refresh')
    expect(page.locator('#wr-refresh')).to_be_enabled()
    expect(give.first).to_have_value('2')
    expect(get.first).to_have_value('1')
    expect(page.locator('#wr-chart .numbers b')).to_have_text(['1,000'])
    expect(changes).to_have_text(['(+206 / +20.6%)'])
    give.first.fill('1')
    get.first.fill('2')
    expect(changes.first).to_have_text('(-206 / -20.6%)')
    expect(give.first).to_have_value('1')
    expect(get.first).to_have_value('2')
    get.nth(1).fill('96')
    expect(changes.first).to_have_text('(-198 / -19.8%)')
    expect(get_total).to_have_text(['802'])
    expect(page.locator('#number')).to_have_text('96')
    expect(page.locator('#wr-chart .numbers b')).to_have_text(['8'])
    page.click('#find')
    expect(grid.locator('[aria-current] span')).to_have_text('96')
    expect(picks.last).to_be_in_viewport()
    expect(picks.last).to_be_focused()
    expect(changes.first).to_have_text('(-198 / -19.8%)')
    get.nth(1).press('Enter')
    expect(get).to_have_count(3)
    get.last.fill('2')
    expect(page.locator('#wr-pick-error')).to_contain_text('more than once')
    get.last.fill('1')
    expect(give.first).to_have_attribute('aria-invalid', 'true')
    for bad in ['0', '97', '-2', '1.5', '2e1']:
        get.last.fill(bad)
        expect(page.locator('#wr-pick-error')).to_contain_text('whole number')
        expect(give_total).to_have_text(['—'])
        expect(get_total).to_have_text(['—'])
        expect(page.locator('#wr-ledgers .wr-total small')).to_have_count(0)
    get.last.fill('3')
    expect(page.locator('#wr-pick-error')).to_be_empty()
    page.locator('#wr-get .wr-remove').last.click()
    expect(changes.first).to_have_text('(-198 / -19.8%)')
    page.click('#wr-give .wr-add')
    expect(give).to_have_count(3)
    give.last.fill('7')
    move_header('give', 'get')
    expect(give.last).to_have_value('7')
    expect(get.last).to_have_value('96')
    move_header('give', 'get')
    page.click('#wr-clear')
    expect(give).to_have_count(2)
    expect(get).to_have_count(2)
    assert all(not field.input_value() for field in page.locator('#wr-ledgers input').all())
    expect(give_total).to_have_text(['0'])
    expect(get_total).to_have_text(['0'])
    expect(page.locator('#wr-ledgers .wr-total small')).to_have_count(0)
    page.click('#wr-get .wr-add')
    for width in [375, 720, 1280]:
        page.set_viewport_size({'width': width, 'height': 850})
        for selector in ['#wr-draft', '#wr-board', '#wr-trades', '#wr-charts', '#wr-ledgers']:
            expect(page.locator(selector)).to_be_visible()
        left, right = [panel.bounding_box() for panel in page.locator('#wr-ledgers > section').all()]
        if width >= 720:
            assert left['y'] == right['y'] and left['x'] < right['x']
            assert give_total.first.bounding_box()['y'] == get_total.first.bounding_box()['y']
        else:
            assert left['y'] + left['height'] <= right['y']
        board_box = page.locator('#wr-board').bounding_box()
        assert page.locator('#wr-trades').bounding_box()['y'] >= board_box['y'] + board_box['height']
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), width
    # Keep empty current slots and append future picks in the order entered.
    page.click('#wr-clear')
    for side in ('give', 'get'):
        panel = page.locator(f'#wr-{side}')
        expect(panel.locator('.wr-add')).to_have_text(['+ Current pick', '+ Future pick'])
        panel.locator('.wr-add-future').click()
        expect(panel.locator('tbody tr')).to_have_count(3)
        expect(panel.locator('tbody tr:last-child select')).to_have_count(1)
        panel.locator('.wr-future-pick input').fill('4' if side == 'give' else '5')
        panel.locator('.wr-add-future').click()
        panel.get_by_role('button', name=f'Add current pick to I {side}').click()
        expect(panel.locator('tbody tr:nth-child(3) input')).to_be_focused()
        expect(panel.locator('tbody tr:nth-child(4) input')).to_have_value('4' if side == 'give' else '5')
        expect(panel.locator('tbody tr:nth-child(5) select')).to_have_count(1)
    page.locator('#wr-give .wr-grip').press('ArrowRight')
    expect(page.locator('#wr-get tbody tr:nth-child(4) input')).to_have_value('5')
    expect(page.locator('#wr-give tbody tr:nth-child(4) input')).to_have_value('4')
    page.locator('#wr-give .wr-grip').press('ArrowLeft')
    # Project future regular slots against the dashboard draft, even while viewing 2026.
    page.click('#wr-clear')
    expect(page.locator('#wr-base-year')).to_have_text('2027')
    expect(page.locator('#wr-rates')).to_be_visible()
    expect(page.locator('#wr-rates')).to_have_css('color', 'rgb(64, 89, 115)')
    expect(page.locator('#wr-rates span')).to_have_text(['1-year discount 29%', '2-year discount 50%'])
    methodology = page.locator('#wr-method')
    toggle = methodology.locator('summary')
    body = methodology.locator('div')
    expect(toggle).to_have_text('How we built the ADL Trade Chart')
    expect(body).to_be_hidden()
    toggle.press('Enter')
    expect(body).to_be_visible()
    for phrase in ['65 ADL trades', '2021–2026', 'Mean absolute error (MAE)',
                   'Leave-one-season-out (LOSO)', 'five drafts', '71 trades', 'discount twice']:
        expect(body).to_contain_text(phrase)
    for width in [320, 1280]:
        page.set_viewport_size({'width': width, 'height': 850})
        assert methodology.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
    toggle.click()
    expect(body).to_be_hidden()
    for rate in page.locator('#wr-rates strong').all():
        expect(rate).to_have_css('color', 'rgb(24, 47, 73)')
    give.first.fill('1')
    page.click('#wr-get .wr-add-future')
    future = page.locator('#wr-get .wr-future-pick input').first
    year_round = page.locator('#wr-get select').first
    expect(year_round.locator('option')).to_have_text([
        f'{year} {rnd}.' for year in (2028, 2029) for rnd in range(1, 6)])
    expect(future).to_be_focused()
    expect(page.locator('#wr-discount')).to_have_count(0)
    future.fill('01')
    expect(get_total).to_have_text(['707'])
    expect(changes).to_have_text(['(-293 / -29.3%)'])
    expect(give_changes).to_have_text(['(+293 / +29.3%)'])
    check_colors()
    year_round.select_option('2-1')
    expect(get_total).to_have_text(['499'])
    for rnd, overall in enumerate([1, 17, 33, 54, 75], 1):
        year_round.select_option(f'1-{rnd}')
        expect(page.locator('#pick')).to_have_value(str(overall))
    future.fill('16')
    expect(page.locator('#pick')).to_have_value('90')
    check_full_chart()
    expect(get_total).to_have_text(['7'])
    for bad in ['0', '17', '1.5', '-1', '2e1']:
        future.fill(bad)
        expect(page.locator('#wr-pick-error')).to_contain_text('1 to 16')
        expect(get_total).to_have_text(['—'])
    year_round.select_option('1-1')
    future.fill('08')
    expect(get_total).to_have_text(['302'])
    check_full_chart()
    page.click('#wr-give .wr-add-future')
    page.locator('#wr-give .wr-future-pick input').fill('8')
    expect(page.locator('#wr-pick-error')).to_contain_text('2028 1.08')
    page.select_option('#wr-give select', '2-1')
    expect(page.locator('#wr-pick-error')).to_be_empty()
    expect(give_total).to_have_text(['1,213'])
    move_header('get', 'give')
    expect(give_total).to_have_text(['1,213'])
    expect(page.locator('#wr-give select')).to_have_value('2-1')
    page.click('#wr-refresh')
    expect(page.locator('#wr-refresh')).to_be_enabled()
    expect(give_total).to_have_text(['1,213'])
    for width in [320, 375, 720, 960, 1280]:
        page.set_viewport_size({'width': width, 'height': 850})
        assert page.locator('#wr-rates').evaluate('el => el.scrollWidth <= el.clientWidth'), width
        assert page.locator('#wr-ledgers td').evaluate_all(
            'cells => cells.every(c => c.scrollWidth <= c.clientWidth)'), width
    page.click('#wr-give .wr-future-pick .wr-remove')
    expect(give_total).to_have_text(['1,000'])
    page.locator('#wr-get .wr-grip').press('ArrowRight')
    page.click('#wr-clear')
    expect(page.locator('.wr-future-pick')).to_have_count(0)
    expect(get_total).to_have_text(['0'])
    # The same year should stay selected when MFL publishes the next draft.
    page.select_option('#wr-year', 'future')
    feed['season'] += 1
    feed['trades'] = {'NFC': [dict(time=1809000000, sides=[
        dict(team='NYG', receives=[dict(year=2027, slot='1.01')]),
        dict(team='CHI', receives=[dict(player='Test Veteran')])])], 'AFC': []}
    feed['rights']['2029'] = [dict(pick, owner=pick['from']) for pick in feed['rights']['2028']]
    feed['results'] = feed.pop('future')
    feed['players'] = [dict(player, id='test', name='Test Rookie')]
    page.click('#wr-refresh')
    expect(page.locator('#wr-year')).to_have_value('results')
    expect(page.locator('#wr-year option:checked')).to_have_text('2027')
    expect(page.locator('#wr-deal-count')).to_have_text('1 trade · 2027 league year')
    expect(deals).to_have_count(1)
    expect(deals.first).to_contain_text('Test Veteran')
    expect(selection).to_have_text('—')
    expect(page.locator('#wr-wait-season')).to_have_text('2027 NFC')
    expect(waits).to_contain_text('after the first pick')
    feed['serverTime'] = 1000
    feed['clocks'] = {'NFC': {'start': 900, 'limit': 160}, 'AFC': {'state': 'Paused'}}
    page.locator('#wr-order button').first.press('Enter')
    expect(years.last.locator('th').first).to_have_text('2029 · 5 picks')
    # A newly reported trade must replace the original right and refresh the open menu.
    buyer = feed['results']['NFC'][0]['owner']
    traded = next(p for p in feed['rights']['2029']
                  if p['round'] == 1 and p['owner'] in ('CHI', 'NYG') and p['owner'] != buyer)
    traded['owner'] = buyer
    page.evaluate("document.getElementById('wr-refresh').click()")
    expect(years.last.locator('th').first).to_have_text('2029 · 6 picks')
    expect(years.last).to_contain_text('⇄ ' + traded['from'])
    expect(years.last.locator('th').last).to_have_text(str(sum(means[1]) + means[1][0]))
    expect(page.locator('#wr-holdings-note')).to_be_hidden()
    total_before = int(page.inner_text('#wr-holdings-total').split()[0].replace(',', ''))
    feed['results']['NFC'][0]['player'] = 'test'
    feed['waits'] = {'NFC': {buyer: {'total': 0, 'average': 0, 'picks': 1}}}
    page.evaluate("document.getElementById('wr-refresh').click()")
    expect(years.first).to_contain_text('Test Rookie LVR QB')
    expect(page.locator('#wr-holdings-total')).to_have_text(f'{total_before - points_by_pick[0]:,} pts')
    page.keyboard.press('Escape')
    expect(selection).to_have_text('Test Rookie LVR QB')
    expect(wait_rows).to_have_count(16)
    expect(wait_rows.last.locator('td:not(:first-child)')).to_have_text(['0 min', '0 min', '1'])
    assert wait_color(wait_rows.last) == [21, 150, 89]
    expect(wait_rows.first.locator('.wr-duration')).to_have_count(0)
    expect(page.locator('#wr-consensus')).to_be_hidden()
    expect(page.locator('#wr-board th')).to_have_text(['Rank', 'Player', 'NFL pick', 'NFC pick', 'AFC pick'])
    expect(timestamp).to_have_count(0)
    timer = page.locator('#wr-time')
    expect(page.locator('#wr-on-clock')).to_contain_text('1.02')
    expect(page.locator('#wr-upcoming')).to_contain_text('1.03')
    expect(timer).to_have_text('00:01:00')
    expect(timer).to_have_text('00:00:59')
    # The team calculator follows live results, including ownership in the newly opened class.
    page.click('[data-mode=team]')
    own.select_option(buyer)
    expect(give_asset.first.locator('option').filter(has_text='1.01 · #1')).to_have_count(0)
    expect(give_asset.first.locator('optgroup[label="2029"] option')).to_have_count(6)
    expect(page.locator('#wr-capital-grid b').nth(1)).to_have_text(f'{total_before - points_by_pick[0]:,} pts')
    position.select_option('QB')
    expect(page.locator('#wr-order tr')).to_have_count(1)
    page.select_option('#wr-round', '3')
    expect(page.locator('#wr-order')).to_have_text('No picks for this selection.')
    expect(page.locator('#wr-on-clock')).to_contain_text('1.02')
    page.click('#wr-next')
    expect(position).to_have_value('')
    expect(page.locator('#wr-order .wr-next')).to_contain_text('1.02')
    page.click('[data-conf=AFC]')
    expect(timer).to_have_text('Paused')
    # An NFC-only selection remains available and unstruck for the AFC.
    expect(page.locator('#wr-available')).to_have_text('1 available')
    expect(rookie_cells.nth(1)).to_have_css('text-decoration-line', 'none')
    expect(rookie_cells.nth(3)).to_have_text('1.01 · ' + buyer)
    expect(rookie_cells.nth(4)).to_have_text('—')
    page.check('#wr-only')
    expect(page.locator('#wr-players')).to_contain_text('Test Rookie')
    page.click('[data-conf=NFC]')
    expect(page.locator('#wr-available')).to_have_text('0 available')
    expect(page.locator('#wr-players')).not_to_contain_text('Test Rookie')
    page.uncheck('#wr-only')
    expect(rookie_cells.nth(1)).to_have_css('text-decoration-line', 'line-through')
    feed['clocks']['NFC']['pauses'] = [[960, 1300]]
    page.click('#wr-refresh')
    expect(timer).to_have_text('00:01:40')
    expect(page.locator('#wr-clock-note')).to_have_text('Paused')
    feed['serverTime'] = 1500
    page.click('#wr-refresh')
    expect(timer).to_have_text('00:00:00')
    expect(page.locator('#wr-clock-note')).to_have_text('Awaiting MFL')
    for pick in feed['results']['NFC'][:-1]:
        pick['player'] = '0000'
    page.click('#wr-refresh')
    expect(page.locator('#wr-upcoming')).to_have_text('—')
    feed['clocks']['NFC'] = {'over': True}
    page.click('#wr-refresh')
    expect(page.locator('#wr-count')).to_have_text('Draft completed')
    expect(page.locator('#wr-summary')).to_be_hidden()
    page.locator('#wr-order button').first.press('Enter')
    expect(years).to_have_count(1)
    expect(years.first).to_contain_text('Skipped')
    expect(page.locator('#wr-holdings-total')).to_have_text('0 pts')
    page.keyboard.press('Escape')
    page.select_option('#wr-year', 'future')
    expect(page.locator('#wr-year option:checked')).to_have_text('2028')
    expect(page.locator('#wr-consensus')).to_be_hidden()
    expect(page.locator('#wr-players')).to_contain_text('Consensus rankings are not yet available')
    page.set_viewport_size({'width':375, 'height':810})
    page.tap('#wr-assets .wr-grip')
    page.tap('#wr-assets .wr-positions button:last-child')
    check_order('give', 'get', 'assets')
    page.reload()
    expect(page.locator('#wr-refresh')).to_be_enabled()
    check_order('give', 'get', 'assets')
    page.set_viewport_size({'width':1280, 'height':900})
    move_header('assets', 'give')
    check_order('assets', 'give', 'get')
    assert not errors, errors
    browser.close()
print('PASS: ADL Pages tracker, feed refresh, league-wide trade chart, calculator and responsive layout.')
