"""Stop before publishing if the current year's league data is missing."""
import csv
import json
import math
from pathlib import Path
import sys

from football_season import current_season


def validate(root, league, year):
    def rows(name):
        with (root / 'data' / name).open(encoding='utf-8-sig') as source:
            return list(csv.DictReader(source))

    roster = json.loads((root / f'data/current_gms_{year}.json').read_text())
    if roster['season'] != year or len(roster['profiles']) != 32:
        raise ValueError('Ownership snapshot does not cover the active season')
    history, weeks = ('bonus_history.csv', 12) if league == 'ADL' else ('historical_weekly.csv', 17)
    previous = [(int(r['week']), r['franchise_id']) for r in rows(history)
                if int(r['season']) == year - 1]
    expected = {(w, f'{i:04}') for w in range(1, weeks+1) for i in range(1, 33)}
    if len(previous) != len(expected) or set(previous) != expected:
        raise ValueError(f'Archive the complete {year-1} franchise history in {history}')
    signatures = []
    for kind in ('top_performances', 'seasonlong_performances'):
        meta = json.loads((root / f'data/trophy_room/{kind}_history.json').read_bytes())['meta']
        if meta['scoringYear'] != year or not meta['scoringRulesSignature']:
            raise ValueError(f'Review {kind} historical scoring for {year}')
        signatures.append(meta['scoringRulesSignature'])
    if signatures[0] != signatures[1]:
        raise ValueError('Weekly and seasonlong historical scoring rules differ')
    seeds = rows(f'elo_seed_{year}.csv')
    if (len(seeds) != 32 or len({r['franchise_name'].strip() for r in seeds}) != 32
            or any(not r['franchise_name'].strip() or not math.isfinite(float(r['elo'])) for r in seeds)):
        raise ValueError('Expected 32 distinct teams with finite Week 0 Elo ratings')
    payouts = json.loads((root / 'config/payouts.json').read_text())
    if (payouts['league'], payouts['season']) != (league, year):
        raise ValueError(f'Review payout configuration for {league} {year}')
    if league == 'FAFL':
        links = rows(f'predecessors_{year}.csv')
        ids = [r['franchise_id'] for r in links]
        if sorted(ids) != [f'{i:04}' for i in range(1, 33)] or any(int(r['season']) != year for r in links):
            raise ValueError('Check season and returning GM mappings')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    if '--archive-previous' in sys.argv:
        from archive_weekly import archive
        archive(root/'data', sys.argv[1], current_season()-1)
    validate(root, sys.argv[1], current_season())
