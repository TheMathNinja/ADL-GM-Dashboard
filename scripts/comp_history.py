"""Archive original ADL awards from completed MFL draftResults and TRADE exports."""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def awards(draft, trades):
    # Each conference has its own set of zero-based DP assets. A draft comment
    # can omit prior transfers. Verify the full ledger against the drafting club.
    transfers = defaultdict(list)
    for event in sorted(trades['transactions']['transaction'], key=lambda t: int(t['timestamp'])):
        if event['type'] != 'TRADE':
            continue
        a, b = event['franchise'], event['franchise2']
        for key, sender, receiver in [('franchise1_gave_up', a, b), ('franchise2_gave_up', b, a)]:
            for asset in event.get(key, '').split(','):
                if not re.fullmatch(r'DP_[0-4]_[0-9]+', asset):
                    continue
                _, r, n = asset.split('_')
                if int(n) >= 16:
                    transfers[sender > '0016', int(r)+1, int(n)+1].append((sender, receiver))
    teams = defaultdict(list)
    units = {u['unit']: u['draftPick'] for u in draft['draftResults']['draftUnit']}
    for afc, unit in enumerate(('CONFERENCE00', 'CONFERENCE01')):
        picks = units[unit]
        slots = {(int(p['round']), int(p['pick'])): p for p in picks}
        if len(slots) != 96 or len(picks) != 96 or not all(p.get('player') for p in picks):
            raise ValueError(f'Incomplete draft for {unit}')
        count = 0
        for (r, n), p in sorted(slots.items()):
            if n <= 16:
                continue
            owner = p['franchise']
            chain = transfers.pop((afc, r, n), [])
            if not chain and 'Pick traded from ' in p.get('comments', ''):
                raise ValueError(f'Missing trade for {unit} {r}.{n}')
            for sender, receiver in reversed(chain):
                if receiver != owner or (sender > '0016') != afc:
                    raise ValueError(f'Broken trade chain for {unit} {r}.{n}')
                owner = sender
            if r not in (3, 4, 5) or not 1 <= int(owner) - 16 * afc <= 16:
                raise ValueError(f'Invalid award for {unit} {r}.{n}')
            teams[owner].append(f'{r}.{n:02d}')
            count += 1
        if count != 16:
            raise ValueError(f'Expected 16 awards for {unit}')
    if transfers:
        raise ValueError('Found trades of unknown compensatory picks')
    return dict(sorted(teams.items()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('year', type=int)
    parser.add_argument('draft', type=Path)
    parser.add_argument('trades', type=Path)
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[1] / 'docs/team-tools/comp-history.json'
    archive = json.loads(path.read_text()) if path.exists() else {}
    if args.year < 2021 or (args.year > 2021 and str(args.year - 1) not in archive):
        parser.error('Archive every completed draft starting in 2021 in sequence')
    archive[str(args.year)] = awards(json.loads(args.draft.read_text()), json.loads(args.trades.read_text()))
    path.write_text(json.dumps(archive, indent=2) + '\n')
