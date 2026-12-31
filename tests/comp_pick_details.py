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
    if route.request.url.startswith('https://a.espncdn.com/i/teamlogos/nfl/'):
        return route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"/>')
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
    if button.locator('img').count():
        assert tip.locator('.comp-tip-label').text_content() == 'Compensatory Picks History'
        assert tip.locator('.comp-tip-team img').get_attribute('src') == button.locator('img').get_attribute('src')
    else:
        assert not tip.locator('img').count()
    values = dict(zip(tip.locator('dt').all_inner_texts(), tip.locator('dd').all_inner_texts()))
    page.keyboard.press('Escape')
    assert not tip.is_visible()
    return values


def check_summary(page, conf, comp):
    table = page.locator('.comp-conference-summary')
    assert not table.locator('.comp-board-note').count()
    assert table.locator('thead th').last.inner_text() == 'Net $'
    # Exercise the same pointer entry on all 112 cells, including zeros.
    summaries = table.locator('tbody tr').evaluate_all("""rows=>rows.map(row=>{
        row.scrollIntoView({block:'center',behavior:'instant'});
        const tip=document.getElementById('comp-pick-tip');
        const cards=[...row.querySelectorAll('button')].map(button=>{
            button.dispatchEvent(new PointerEvent('pointerenter',{pointerType:'mouse'}));
            if(tip.hidden||!button.hasAttribute('aria-describedby'))throw Error('Missing details');
            const logo=tip.querySelector('.comp-tip-team img');
            if(button.closest('th')){
                if(tip.querySelector('.comp-tip-label').textContent!=='Compensatory Picks History')throw Error('Wrong history heading');
                if(!logo || logo.src!==row.querySelector('th img').src)throw Error('Wrong team logo');
            }else if(logo)throw Error('Stale team logo');
            const lines=[...tip.querySelectorAll('dt')].map(dt=>[dt.textContent,dt.nextElementSibling.textContent]);
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
            return lines;
        });
        return [row.dataset.franchiseId,Array.from(row.cells,c=>c.textContent),cards];
    })""")
    assert len(summaries) == 16
    picks = page.locator('.comp-board-table tbody tr').evaluate_all("""rows=>rows.map(r=>[
        r.querySelector('.comp-board-team span').textContent,r.cells[0].textContent.trim(),
        r.cells[2].textContent,!!r.dataset.playerId])""")
    for fid, values, cards in summaries:
        name = next(t['franchise_name'] for t in comp['teams'] if t['franchise_id'] == fid)
        won, lost, gained, net, bonus, total, ledger = cards
        for year, slots in won:
            assert int(slots.split()[0]) == len(history[year].get(fid, []))
        events = [e for e in comp['events'] if e['franchise_id'] == fid]
        for lines, side in [(lost, 'LOST'), (gained, 'GAINED')]:
            group = [e for e in events if e['cfa_event'] == side]
            assert len(lines) == len(group)+1
            assert lines[-1][1] == "${:.2f}m".format(sum(e['win_bid'] for e in group))
            for e in group:
                player = ' '.join(reversed(e['player_name'].split(', ')))
                assert any(label.startswith(player+' ') and amount == f"${e['win_bid']:.2f}m"
                           for label, amount in lines), (name, player, lines)
        assert net[0][1] == values[3] and len(net)-1 == abs(int(values[3]))
        offsets = [x for x in comp['cancel']['cancels'] if x['franchise_id'] == fid]
        for label, amount in net[1:]:
            assert [label, amount] in (lost if int(values[3]) > 0 else gained)
            assert not any(label.startswith(' '.join(reversed(x[key].split(', ')))+' ')
                           for x in offsets for key in ('lost_player_name', 'gained_player_name'))
        assert ledger == [[lost[-1][1]+' − '+gained[-1][1], values[6]],
                          ['Lost',lost[-1][1]], *lost[:-1], ['Gained',gained[-1][1]], *gained[:-1]]
        expected = [(slot, reason, player) for owner, slot, reason, player in picks if owner == name]
        assert total[0][1] == values[5] and len(total)-1 == len(expected)
        assert len(bonus) == int(values[4])
        for slot, reason, player in expected:
            assert dict(total[1:])[slot] == ('Net salary bonus' if 'BONUS PICK' in reason else reason)
            if not player:
                assert dict(bonus)[slot].startswith('Net salary loss' if 'BONUS PICK' in reason else reason)
    print(conf, 'all 112 summary cards passed')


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
                if column == 2:
                    logo = tip.locator('.comp-tip-team img')
                    logo.wait_for()
                    logo.evaluate('img=>img.decode()')
                    bounds = logo.bounding_box()
                    heading = tip.locator('.comp-tip-heading').bounding_box()
                    assert bounds['x'] >= heading['x'] + heading['width']
                    assert bounds['y'] < heading['y']
                box = tip.bounding_box()
                assert box['x'] >= 0 and box['x']+box['width'] <= 320 and box['y'] >= 0
                assert box['y']+box['height'] <= 850
                button.tap()
                assert not tip.is_visible()
            page.get_by_role('button', name='Team summary').tap()
            summary = page.locator('.comp-conference-summary')
            assert summary.locator('.comp-summary-scroll').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
            ledger = summary.locator('tbody tr', has_text='PIT').locator('td:last-child button')
            ledger.tap()
            tip.locator('.comp-tip-label', has_text='Net $').wait_for()
            assert tip.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
            ledger.tap()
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
            check_summary(page, conf, comp)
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
