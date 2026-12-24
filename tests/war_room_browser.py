"""Exercise the ADL Pages module without network access or a running Shiny app."""
import json
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1] / 'docs'
feed = json.loads((root / 'war-room/snapshot.json').read_text())
feed.pop('nflRoundStarts')  # MFL supplies only the within-round pick.
first = feed['results']['NFC'][0]
player = next(p for p in feed['players'] if p['id'] == first['player'])

def check_origins(page, picks):
    origins = [pick['origin'] for pick in picks]
    cells = page.locator('#wr-order td:nth-child(4)')
    expect(cells).to_have_text(['' if o == 'Own' else o.removeprefix('via ') for o in origins])
    labels = ['Traded from ' + o[4:] for o in origins if o.startswith('via ')]
    icons = cells.get_by_role('img')
    expect(icons.locator('svg')).to_have_count(len(labels))
    logos = {t['code']: t['logo'] for t in feed['teams'].values()}
    expected = [logos[o[4:]] for o in origins if o.startswith('via ')]
    assert cells.locator('svg + .wr-club img').evaluate_all('images => images.map(i => i.src)') == expected
    assert icons.evaluate_all("icons => icons.map(icon => icon.ariaLabel)") == labels
    assert icons.evaluate_all("icons => icons.map(icon => icon.title)") == labels


with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    base = 'https://themathninja.github.io/ADL-GM-Dashboard/'
    def route_request(route):
        url = route.request.url
        if url.startswith(base):
            asset = root / url[len(base):].split('?')[0]
            route.fulfill(path=asset/'index.html' if asset.is_dir() else asset)
        elif '?tool=war-room-feed' in url:
            route.fulfill(json=feed, headers={'Access-Control-Allow-Origin': 'https://themathninja.github.io'})
        else:
            route.abort()

    selected = first['player']
    first['player'] = ''
    page.route('**/*', route_request)
    page.goto(base + 'war-room/')
    expect(page.locator('#wr-refresh')).to_be_enabled()
    expect(page.locator('#wr-warning')).to_be_hidden()
    expect(page.locator('#wr-draft h2').first).to_contain_text('ADL Draft Board')
    expect(page.locator('#wr-year option:checked')).to_have_text('2027')
    expect(page.locator('#season')).to_have_text('2027')
    for conference in ('AFC', 'NFC'):
        page.click(f'[data-conf={conference}]')
        check_origins(page, feed['future'][conference])
        expect(page.locator('#wr-summary img')).to_have_count(2)
        expect(page.locator('#wr-time')).to_have_text('Not started')
        expect(page.locator('#wr-on-clock')).to_contain_text(feed['future'][conference][0]['owner'])
        expect(page.locator('#wr-upcoming')).to_contain_text(feed['future'][conference][1]['owner'])
        expect(page.locator('#wr-last')).to_have_text('Selection')
        expect(page.locator('#wr-order td:last-child')).to_have_text(['—'] * 96)
        expect(page.locator('#wr-order time')).to_have_count(0)
    page.select_option('#wr-year', 'results')
    check_origins(page, feed['results']['NFC'])
    expect(page.locator('#season')).to_have_text('2026')
    assert page.locator('#wr-order tr').count() == 96
    assert '1.01' in page.inner_text('#wr-summary')
    selection = page.locator('#wr-order tr:first-child td:last-child > span')
    timestamp = page.locator('#wr-order tr:first-child time')
    expect(selection).to_have_text('—')
    expect(timestamp).to_have_count(0)
    page.fill('#wr-search', player['name'])
    expect(page.locator('#wr-board th')).to_have_text(['Rank', 'Player', 'NFL pick', 'ADL pick'])
    expect(page.locator('#wr-players td')).to_have_text(['1', 'Fernando Mendoza LVR QB', '1 (1-1)', '—'])
    first['player'] = selected
    page.click('#wr-refresh')
    expect(page.locator('#wr-players')).not_to_contain_text(player['name'])
    expect(selection).to_have_text('Fernando Mendoza LVR QB')
    expect(timestamp).to_be_visible()
    expect(timestamp).to_have_text('Tue Apr 28 8:00:48 a.m. ET 2026')
    expect(timestamp).to_have_attribute('datetime', '2026-04-28T12:00:48.000Z')
    expect(page.locator('#wr-count')).to_have_text('Draft completed')
    expect(page.locator('#wr-summary')).to_be_hidden()
    page.uncheck('#wr-only')
    assert first['slot'] in page.inner_text('#wr-players')
    page.fill('#wr-search', '')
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
    page.click('[data-conf=AFC]')
    check_origins(page, feed['results']['AFC'])
    expect(timestamp).to_have_text('Tue Apr 28 8:08:44 a.m. ET 2026')
    expect(page.locator('#wr-order tr').filter(has_text='Skipped').locator('time')).to_have_text(
        'Sun May 3 12:00:20 a.m. ET 2026')
    assert 'Skipped' in page.inner_text('#wr-order')
    page.select_option('#wr-year', 'future')
    assert page.locator('#wr-capital tr').count() == 16
    assert 'Comp ·' in page.inner_text('#wr-order')
    expect(page.locator('#wr-trades')).to_be_visible()
    page.select_option('#wr-year', 'results')
    expect(page.locator('#war-room [data-view]')).to_have_count(0)
    expect(page.locator('#wr-trades #wr-charts')).to_be_visible()
    expect(page.locator('#wr-charts polyline')).to_have_count(6)
    page.select_option('#view', 'gap')
    expect(page.locator('#wr-charts polyline')).to_have_count(2)
    assert page.locator('#wr-charts tbody tr').count() == 96
    expect(page.locator('#current.in-use')).to_be_visible()
    page.click('[data-chart=NFC]')
    page.click('[data-pick="2"]')
    page.click('[data-side="1"]')
    page.click('[data-pick="1"]')
    for delta in ['+250', '+214', '+212']:
        assert delta in page.inner_text('#wr-comparison')
    expect(page.locator('#pick')).to_have_value('1')
    page.click('[data-conf=NFC]')
    page.click('#wr-refresh')
    expect(page.locator('#wr-refresh')).to_be_enabled()
    expect(page.locator('[data-remove]')).to_have_count(2)
    page.select_option('#wr-basis', 'both')
    expect(page.locator('#both.in-use')).to_be_visible()
    for delta in ['+250', '+233', '+228']:
        assert delta in page.inner_text('#wr-comparison')
    page.click('#wr-swap')
    assert '-250' in page.inner_text('#wr-comparison')
    page.click('[data-side="1"]')
    page.click('[data-pick="96"]')
    assert '-244' in page.inner_text('#wr-comparison')
    expect(page.locator('#number')).to_have_text('96')
    page.click('#find')
    expect(page.locator('#wr-all-values tr.active th')).to_have_text('96')
    expect(page.locator('#wr-all-values tr.active')).to_be_in_viewport()
    assert '-244' in page.inner_text('#wr-comparison')
    page.click('#wr-clear')
    assert not page.locator('[data-remove]').count()
    for width in [375, 1280]:
        page.set_viewport_size({'width': width, 'height': 850})
        for selector in ['#wr-draft', '#wr-board', '#wr-trades', '#wr-charts', '#wr-values']:
            expect(page.locator(selector)).to_be_visible()
        board_box = page.locator('#wr-board').bounding_box()
        assert page.locator('#wr-trades').bounding_box()['y'] >= board_box['y'] + board_box['height']
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), width
    # The same year should stay selected when MFL publishes the next draft.
    page.select_option('#wr-year', 'future')
    feed['season'] += 1
    feed['results'] = feed.pop('future')
    feed['players'] = [dict(player, id='test', name='Test Rookie')]
    page.click('#wr-refresh')
    expect(page.locator('#wr-year')).to_have_value('results')
    expect(page.locator('#wr-year option:checked')).to_have_text('2027')
    expect(selection).to_have_text('—')
    feed['serverTime'] = 1000
    feed['clocks'] = {'NFC': {'start': 900, 'limit': 160}, 'AFC': {'state': 'Paused'}}
    feed['results']['NFC'][0]['player'] = 'test'
    page.click('#wr-refresh')
    expect(selection).to_have_text('Test Rookie LVR QB')
    expect(timestamp).to_have_count(0)
    timer = page.locator('#wr-time')
    expect(page.locator('#wr-on-clock')).to_contain_text('1.02')
    expect(page.locator('#wr-upcoming')).to_contain_text('1.03')
    expect(timer).to_have_text('00:01:00')
    expect(timer).to_have_text('00:00:59')
    page.select_option('#wr-round', '3')
    expect(page.locator('#wr-on-clock')).to_contain_text('1.02')
    page.click('[data-conf=AFC]')
    expect(timer).to_have_text('Paused')
    page.click('[data-conf=NFC]')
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
    assert not errors, errors
    browser.close()
print('PASS: ADL Pages tracker, feed refresh, both trade groups, calculator and responsive layout.')
