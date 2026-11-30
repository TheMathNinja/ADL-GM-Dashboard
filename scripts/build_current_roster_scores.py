"""Build Current Scoring statistics for the published final rosters."""
import argparse
import json
from pathlib import Path

from import_trophy_rosters import PlayerReport, starter_weeks

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs/trophy-room'


def build(cache, league):
    destination = DOCS / 'current-roster-scores'
    destination.mkdir(exist_ok=True)
    for path in sorted((DOCS / 'rosters').glob('[0-9][0-9][0-9][0-9].json')):
        roster = json.loads(path.read_bytes())
        year, end = roster['year'], roster['throughWeek']
        if year >= 2026:
            continue
        archive = json.loads((DOCS / 'week-range' / path.name).read_bytes())
        assert archive['through'] == end
        current = {row[0]: row[4] for row in archive['modes']['current']['players']}
        report = PlayerReport(end)
        report.feed((cache / f'{league}-{year}-player-report.html').read_text(encoding='utf8'))
        lid = archive['leagueId']
        weekly = json.loads((cache / f'{year}-allWeeklyResults-{lid}.json').read_bytes())
        starts = starter_weeks(weekly['allWeeklyResults'], report.players, end)
        result = {}
        for pid, native in roster['players'].items():
            played = report.players.get(pid, {}).get('weeks', {})
            started = starts.get(pid, set())
            assert native['gp'] == len(played) and native['starts'] == len(started), (year, pid)
            scores = current.get(pid, [False] * end)
            def totals(weeks):
                values = [scores[w - 1] for w in weeks]
                if any(type(value) is not int for value in values):
                    return None, None
                points = sum(values) / 10
                return points, points / len(values) if values else None
            points, ppg = totals(played)
            starter_points, starter_ppg = totals(started)
            result[pid] = dict(points=points, ppg=ppg, starterPoints=starter_points,
                               starterPpg=starter_ppg)
        (destination / path.name).write_text(json.dumps(result, separators=(',', ':')), encoding='utf8')
        print(league, year, len(result), 'players;', sum(p['points'] is None for p in result.values()), 'incomplete reconstructions')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--league', choices=['ADL', 'FAFL'], required=True)
    parser.add_argument('--cache', type=Path, required=True)
    args = parser.parse_args()
    build(args.cache, args.league)
