"""Check the conference board against original awards, roster and auction records."""
import json
from datetime import date
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1] / 'docs'
base = 'https://themathninja.github.io/ADL-GM-Dashboard/'
live = '--live' in sys.argv
history = json.loads((root / 'team-tools/comp-history.json').read_text())
for season, teams in history.items():
    for afc in (False, True):
        slots = [slot for team, picks in teams.items() if (int(team) > 16) == afc for slot in picks]
        assert len(set(slots)) == len(slots) == 16
# These two slots changed hands before the transfers shown in the draft comments.
assert '3.18' in history['2022']['0014']
assert '4.18' in history['2023']['0004']


def serve(route):
    if route.request.url.startswith(base):
        path = root / urlsplit(route.request.url[len(base):]).path
        if path.is_dir():
            path /= 'index.html'
        if path.is_file() and path.resolve().is_relative_to(root):
            return route.fulfill(path=path)
    route.abort()


def card(button):
    page.mouse.move(1, 1)
    button.scroll_into_view_if_needed()
    button.hover()
    tip.wait_for()
    assert button.get_attribute('aria-describedby') == 'comp-pick-tip'
    values = dict(zip(tip.locator('dt').all_inner_texts(), tip.locator('dd').all_inner_texts()))
    page.keyboard.press('Escape')
    assert not tip.is_visible()
    return values


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors = []
    for touch in (False, True):
        page = browser.new_page(viewport={'width': 320 if touch else 1366, 'height': 850},
                                has_touch=touch, is_mobile=touch)
        page.set_default_timeout(15000 if live else 6500)
        page.on('pageerror', lambda error: errors.append(str(error)))
        if not live:
            page.route('**/*', serve)
        with page.expect_response('**/team-tools/board.json') as response:
            page.goto(base + 'comp/?team=KCC', wait_until='domcontentloaded')
        d = response.value.json()
        comp = d['comp']
        clubs = {t['franchise_id']: t['franchise_name'] for t in comp['teams']}
        codes = {b['franchise']: b['franchise_name'] for b in comp['brands']}
        tip = page.locator('#comp-pick-tip')
        table = page.locator('.comp-board-table')
        table.wait_for()
        first = table.locator('tbody tr').first
        if touch:
            assert table.evaluate('t=>t.scrollWidth<=t.clientWidth+1')
            for column in (2, 3, 4):
                button = first.locator(f'td:nth-child({column}) button')
                button.tap()
                tip.wait_for()
                box = tip.bounding_box()
                assert box['x'] >= 0 and box['x']+box['width'] <= 320 and box['y'] >= 0
                assert box['y']+box['height'] <= 850
                button.tap()
                assert not tip.is_visible()
            print('Mobile tap and dismissal passed')
            break
        page.keyboard.press('Tab')
        first.locator('td:nth-child(2) button').focus()
        tip.wait_for()
        page.keyboard.press('Tab')
        tip.locator('.comp-tip-label', has_text='Current contract').wait_for()
        page.keyboard.press('Escape')
        assert not tip.is_visible()
        for conf in ('AFC', 'NFC'):
            if conf == 'NFC':
                page.locator('.radio-inline span', has_text=conf).click()
                page.locator('.comp-pick-board h3', has_text='NFC').wait_for()
            checked = 0
            for row in table.locator('tbody tr').all():
                team = row.locator('.comp-board-team')
                name = team.locator('span').inner_text()
                if name == 'Pending':
                    assert not row.locator('button').count()
                    continue
                fid = next(k for k, v in clubs.items() if v == name)
                awards = card(team.locator('button'))
                for year, records in history.items():
                    picks = records.get(fid, [])
                    assert awards[year] == (str(len(picks))+' · '+', '.join(picks) if picks else '0'), (name, year, awards)
                pid = row.get_attribute('data-player-id')
                if not pid:
                    assert row.locator('button').count() == 1
                    continue
                q = next(p for p in d['quotes'] if p['id'] == pid and p['conference'] == conf)
                contract = card(row.locator('td:nth-child(3) button'))
                assert contract['ADL team'] == codes[q['team']] and contract['Contract'] == q['contract']
                assert contract['Salary'] == f"${q['salary']:.2f}m" and int(contract['Years left']) == q['years']
                assert int(contract['Final season']) == d['season'] + q['years'] - 1
                win = next(e for e in comp['events'] if e['player_id'] == pid and e['conference'] == conf
                           and e['acquired'] == 'auction' and e['cfa_event'] == 'GAINED')
                bid = card(row.locator('td:last-child button'))
                assert bid['Won by'] == clubs[win['franchise_id']]
                assert bid['Won on'] == date.fromisoformat(win['date']).strftime('%b %-d, %Y')
                assert bid.get('Forced by', bid.get('Competing bidder')) in clubs.values(), bid
                if conf == 'AFC' and d['season'] == 2026:
                    if pid == '13604':
                        assert bid['Forced by'] == 'New England Patriots'
                    if pid == '11671':
                        assert bid['Competing bidder'] == 'Cleveland Browns'
                checked += 1
            assert checked == sum(p['pick_source'] == 'NET' for p in comp['conferences'][conf]['picks'])
            print(conf, 'verified team history and', checked, 'player contracts and auctions')
        page.close()
    assert not errors, errors
    browser.close()
