"""Exercise the Pages tracker against the actual Draft Forecast and partial finality."""
import csv
import json
import shutil
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1] / 'docs'
base = 'https://themathninja.github.io/ADL-GM-Dashboard/'
board = json.loads((root / 'team-tools/board.json').read_text())
comp = board['comp']
report = (root / 'playoff-picture/index.html').read_text()
draft, _ = json.JSONDecoder().raw_decode(report.split('const draft=', 1)[1])
teams = {t['franchise_id']: t['franchise_name'] for t in comp['teams']}
with (root.parent / 'data/ext_candidates.csv').open(newline='') as source:
    positions = {r['player_id']: (r['player_team'], r['player_pos']) for r in csv.DictReader(source)}
for agent in json.loads((root / 'team-tools/views/scenarios.json').read_text())['agents'] or []:
    positions.setdefault(agent['player_id'], agent['player'].split()[-2:])


def serve(route):
    url = route.request.url
    if url == base + 'playoff-picture/index.html':
        if report is None:
            return route.abort()
        return route.fulfill(body=report, content_type='text/html')
    if url.startswith(base):
        path = root / urlsplit(url[len(base):]).path
        if path.is_dir():
            path = path / 'index.html'
        if path.is_file() and path.resolve().is_relative_to(root):
            return route.fulfill(path=path)
    route.abort()


def check(page, conf, order):
    awards = comp['conferences'][conf]
    expected = [r['Team'] for r in awards['display']]
    count = sum(p['pick_source'] == 'FILLER' for p in awards['picks'])
    for i in range(count):
        expected[len(expected)-count+i] = order.get(i+1, 'Pending')
    selected = page.locator('.comp-team-identity h2').inner_text()
    assert page.locator('.comp-board-team span').all_text_contents() == expected
    assert page.locator('.comp-board-pick').all_text_contents() == [r['Pick'] for r in awards['display']]
    note = page.locator('.comp-pick-board .comp-board-note')
    tied = any(r['Pick'].endswith('(t)') for r in awards['display'])
    assert note.inner_text() == ('Projected picks may change until ADL finalizes its end-of-season salary rankings.'
                                 + (' (t) marks a tie within the same round and pick type.' if tied else ''))
    assert note.locator('a').count() == 0
    assert 'salary ties' not in page.locator('#output').text_content().lower()
    assert page.locator('.comp-board-table thead th').all_text_contents() == [
        'Pick', 'Team', 'Earned By', 'Bid/Sal']
    bids = page.locator('.comp-board-table tbody td:last-child').all_text_contents()
    reasons = page.locator('.comp-board-table tbody td:nth-child(3)').all_text_contents()
    players = sorted((p for p in awards['picks'] if p['pick_source'] == 'NET'),
                     key=lambda p: (p['comp_round'], -p['win_bid'], p['franchise_name'], p['player_name']))
    for i, pick in enumerate(players):
        assert bids[i] == f"${pick['win_bid']:.1f}m"
        name = awards['display'][i]['Player']
        assert reasons[i] == ' '.join((name, *positions.get(pick['player_id'], ()))), reasons[i]
    for i in range(len(players), len(reasons) - count):
        assert reasons[i] == awards['display'][i]['Player']
        assert bids[i] == awards['display'][i]['Salary']
    assert bids[len(bids)-count:] == ['—'] * count
    assert reasons[len(reasons)-count:] == [f'{conf} draft order #{i+1}' for i in range(count)]
    assert page.locator('.comp-board-team img').count() == 16 - expected.count('Pending')
    assert page.locator('tr.is-selected-team .comp-board-team span').all_text_contents() == [selected]*expected.count(selected)
    assert page.locator('.comp-total strong, .comp-summary-picks strong').all_text_contents() == [str(expected.count(selected))]*2
    assert page.locator('.comp-ledger-footer').is_visible()
    # Compare all 16 franchises against the qualifying events and the resolved board.
    table = page.locator('.comp-conference-summary table')
    assert table.locator('thead th').all_text_contents() == [
        'Team', 'Lost', 'Gained', 'Net CFAs', 'Bonus Pick', 'Net Picks', 'Net $']
    bonuses = Counter(p['franchise_name'] for p in awards['picks'] if p['pick_source'] == 'BONUS')
    bonuses.update(order[slot] for slot in range(1, count + 1) if slot in order)
    rows = table.locator('tbody tr').evaluate_all('rows=>rows.map(r=>Array.from(r.cells,c=>c.textContent))')
    assert len(rows) == 16
    assert [int(r[5]) for r in rows] == sorted((int(r[5]) for r in rows), reverse=True)
    actual = {r[0]: r[1:] for r in rows}
    for team in (t for t in comp['teams'] if t['conference'] == conf):
        code = next(b['franchise'] for b in comp['brands'] if b['franchise_name'] == team['franchise_name'])
        events = [e for e in comp['events'] if e['franchise_id'] == team['franchise_id']]
        lost = [e['win_bid'] for e in events if e['cfa_event'] == 'LOST']
        gained = [e['win_bid'] for e in events if e['cfa_event'] == 'GAINED']
        salary = round(sum(lost) - sum(gained), 2)
        assert actual[code] == [str(len(lost)), str(len(gained)), str(len(lost)-len(gained)),
                                str(bonuses[team['franchise_name']]), str(expected.count(team['franchise_name'])),
                                ('−' if salary < 0 else '') + f'${abs(salary):.2f}m'], code
    assert table.locator('tr[aria-current=true] abbr').get_attribute('aria-label') == selected


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(viewport={'width': 390, 'height': 840})
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', serve)
    for conf in ('NFC', 'AFC'):
        order = {r['postseason']['currentPick']: teams[r['franchise_id']]
                 for r in draft[conf] if r.get('postseason', {}).get('final') is True}
        page.goto(base + 'comp/?conference=' + conf)
        page.wait_for_selector('.comp-board-team')
        check(page, conf, order)
        summary = page.locator('.comp-conference-summary')
        picks = page.locator('.comp-pick-board')
        page.get_by_role('button', name='Team summary').click()
        assert summary.is_visible() and not picks.is_visible()
        for width in (390, 320):
            page.set_viewport_size({'width': width, 'height': 840})
            assert page.locator('.comp-summary-scroll').evaluate('e=>e.scrollWidth<=e.clientWidth+1'), width
        page.set_viewport_size({'width': 1366, 'height': 900})
        assert picks.is_visible() and summary.bounding_box()['x'] > picks.bounding_box()['x']
        assert summary.bounding_box()['y'] == picks.bounding_box()['y']
        page.set_viewport_size({'width': 390, 'height': 840})
        page.get_by_role('button', name='Projected picks').click()
        assert picks.is_visible() and not summary.is_visible()
        for width in (320, 390):
            page.set_viewport_size({'width': width, 'height': 840})
            assert picks.locator('.comp-board-table').evaluate('e=>e.scrollWidth<=e.clientWidth+1'), width
        if 1 in order:
            page.get_by_role('combobox', name='Team').select_option(label=order[1])
            page.locator('.comp-team-identity h2', has_text=order[1]).wait_for()
            check(page, conf, order)
        print(conf, 'draft order and totals passed')
        for team in (t for t in comp['teams'] if t['conference'] == conf):
            page.get_by_role('combobox', name='Team').select_option(team['franchise_id'])
            page.locator('.comp-team-identity h2', has_text=team['franchise_name']).wait_for()
            assert not page.locator('.comp-note').count()
            for side, event in [('lost', 'LOST'), ('won', 'GAINED')]:
                entries = [r for r in comp['events'] + comp['below_threshold_events']
                           if r['franchise_id'] == team['franchise_id'] and r['cfa_event'] == event]
                names = page.locator(f'.comp-{side}-cell .comp-person-copy strong').all_text_contents()
                expected = [' '.join(positions[r['player_id']]) for r in entries]
                assert Counter(' '.join(n.split()[-2:]) for n in names) == Counter(expected), (team, side, names, expected)
                if any(r['player_id'] == '13604' for r in entries):
                    assert 'Saquon Barkley ' + ' '.join(positions['13604']) in names
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        print(conf, 'CFA player labels passed')

    # Change the forecast alone. Slot one is provisional and must not shift slot two.
    # Give slot two to a salary bonus recipient to exercise both awards on one row.
    nfc = draft['NFC']
    bonus_id = next((p['franchise_id'] for p in comp['conferences']['NFC']['picks']
                     if p['pick_source'] == 'BONUS'), None)
    if bonus_id:
        i = next(i for i, row in enumerate(nfc) if row['franchise_id'] == bonus_id)
        nfc[i], nfc[-2] = nfc[-2], nfc[i]
    for conf, rows in draft.items():
        for slot, row in enumerate(reversed(rows), 1):
            row['postseason'] = dict(franchise_id=row['franchise_id'], currentPick=slot, final=slot == 2)
    report = f"<title>ADL {board['season']} Playoff Picture</title>const draft={json.dumps(draft)};const other=0;"
    page.goto(base + 'comp/?conference=NFC')
    page.wait_for_selector('.comp-board-team')
    check(page, 'NFC', {2: teams[draft['NFC'][-2]['franchise_id']]})
    duplicate = report.replace('"currentPick": 1,', '"currentPick": 2,')
    for report in (duplicate, report.replace(str(board['season']), '1999', 1), 'invalid', None):
        page.reload()
        page.wait_for_selector('.comp-board-team')
        check(page, 'NFC', {})
    assert not errors, errors
    browser.close()
    print('Compensatory draft order passed')
