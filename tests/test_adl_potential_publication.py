"""Verify that issued ADL 2026 reports share the weekly score source."""
import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PublishedScores(unittest.TestCase):
    def test_observed_scores(self):
        with (ROOT / 'data/weekly_team_metrics.csv').open() as source:
            rows = [r for r in csv.DictReader(source) if r['season'] == '2026']
        scores = {(int(r['week']), r['franchise_id']): float(r['potential_points']) for r in rows}
        names = {r['franchise_name']: r['franchise_id'] for r in rows}
        self.assertEqual(len(names), 32)
        bonus = json.loads((ROOT / 'docs/bonus-games/snapshots.json').read_text())
        for key, teams in bonus['weeks'].items():
            n = int(key)
            for team in teams:
                points = [scores[w, team['id']] for w in range(1, n+1)]
                self.assertAlmostEqual(team['potential'], sum(points)/n)
                for event in team['events']:
                    self.assertAlmostEqual(event['potential_points'], sum(points[event['start']-1:event['end']]))
            for week, observations in bonus['observations'][key].items():
                for row in observations:
                    self.assertAlmostEqual(row['potential'], scores[int(week), row['id']])
        ranges = json.loads((ROOT / 'docs/trophy-room/week-range/2026.json').read_text())
        for mode in ('native', 'current'):
            for team in ranges['modes'][mode]['teams']:
                for row in team['weeks']:
                    self.assertAlmostEqual(row['potential'], scores[row['week'], names[team['franchise']]])


if __name__ == '__main__':
    unittest.main()
