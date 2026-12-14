import csv
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from adl_optimal import audit, optimal


class OptimalTest(unittest.TestCase):
    def test_completed_matchups(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source.csv'
            result = Path(tmp) / 'result'
            groups = {}
            with source.open('w') as output:
                writer = csv.writer(output)
                writer.writerow(['week', 'franchise_id', 'pos', 'player_score'])
                for week in range(1, 14):
                    path = ROOT / f'docs/bonus-games/matchups/week-{week:02}.json'
                    data = json.loads(path.read_text())
                    self.assertEqual(data['season'], 2026)
                    for team in data['teams']:
                        pool = team['starters'] + team['bench']
                        groups[week, team['name']] = pool
                        for p in pool:
                            writer.writerow([week, team['id'], p['position'], p['score']])
            self.assertEqual(len(groups), 416)
            audit(source, result)
            flags = iter(map(int, result.read_text().splitlines()))
            scores = {}
            for key, pool in groups.items():
                selected = [p for p in pool if next(flags)]
                self.assertEqual(len(selected), 21)
                scores[key] = sum(Decimal(str(p['score'])) for p in selected)
            self.assertIsNone(next(flags, None))
            for key, expected in [((6,'Los Angeles Chargers'),'214.4'),
                                  ((7,'Dallas Cowboys'),'256.2'),
                                  ((10,'Washington Commanders'),'256.6'),
                                  ((11,'New England Patriots'),'172.2'),
                                  ((13,'Las Vegas Raiders'),'280.7')]:
                self.assertEqual(scores[key], Decimal(expected))

    def test_incomplete_pool(self):
        with self.assertRaises(ValueError):
            optimal([])


if __name__ == '__main__':
    unittest.main()
