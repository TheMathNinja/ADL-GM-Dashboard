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

    def test_advancement_does_not_partition_conference_seeds(self):
        from bracket import make_games
        field = {c: [dict(name=c+str(i), seed=i, apPct=(17-i)/17,
                          record='6-6', logo='', ppg=120, pot=150)
                     for i in range(1,17)] for c in ('NFC','AFC')}
        teams = [t for group in field.values() for t in group]
        # No. 7 upsets No. 2 despite a large cumulative All-Play deficit.
        scores = {w: {t['name']: dict(points=101 if t['seed']==7 else 100,
                                      potential=120) for t in teams} for w in range(13,17)}
        elo = {w: {t['name']: 1500 for t in teams} for w in range(12,17)}
        games = make_games(field,16,scores,elo,30)
        for week in (15,16,17):
            current = {t['name']: t for g in games if g['week']==week for t in g['teams']}
            for conf in field:
                playoff = [current[conf+str(i)] for i in range(1,8)]
                ordered = sorted(playoff,key=lambda t: -t['allPlayPct'])
                self.assertEqual([t['seed'] for t in ordered],list(range(1,8)))
                self.assertEqual(current[conf+'2']['seed'],2)
        self.assertTrue(any(g['week']==15 and g['title']=='Divisional Round'
                            and {t['name'] for t in g['teams']}=={'NFC1','NFC7'} for g in games))
