import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from bracket import score_sum, score_order_key


class PostseasonScores(unittest.TestCase):
    def test_series(self):
        contract = json.loads((Path(__file__).parent / 'fixtures/postseason_scores.json').read_text())
        for case in contract['examples']:
            teams = [dict(seed=seed, aggregate=score_sum(*legs))
                     for seed, legs in zip(case['seeds'], case['legs'])]
            winner = min(teams, key=lambda t: score_order_key(t, True))
            self.assertEqual(teams.index(winner), case['winner'])
