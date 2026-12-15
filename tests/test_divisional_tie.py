"""Reproduce the Week 14 tie and verify the next round independently of MFL."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from live_win_probability import align_divisional_opponents
from write_mfl import schedule_rows


class DivisionalTie(unittest.TestCase):
    def test_preliminary_slate(self):
        prior = json.loads((ROOT / 'data/preliminary_week15_2026.json').read_text())
        teams = {}
        games = []
        for away, home in schedule_rows(prior):
            teams[away] = [] if home == 'BYE' else [home]
            if home != 'BYE':
                teams[home] = [away]
        for g in prior['games']:
            names = [g['home'], g['away']] + ([g['third']] if g['third'] else [])
            names = [{'0001':'0011','0011':'0003','0003':'0014','0014':'0001'}.get(n,n) for n in names]
            games.append(dict(week=15,title=g['title'],teams=[
                dict(name=n,seed=i+1,allPlayPct=80-i) for i,n in enumerate(names)]))
        snapshot = dict(league='ADL',season=2026,week=15,teams=[
            dict(id=i,opponentIds=opp) for i,opp in teams.items()])
        bracket = dict(league='ADL',season=2026,completedWeek=14,games=games)
        directory = dict(through_week=12,weeks={'12':[dict(name=i,id=i) for i in teams]})
        align_divisional_opponents(snapshot,(bracket,directory))
        actual = {t['id']: t['opponentIds'] for t in snapshot['teams']}
        self.assertEqual(actual['0003'], ['0004'])
        self.assertEqual(actual['0005'], ['0011'])
        self.assertEqual(actual['0001'], [])
        for i, opponents in actual.items():
            for other in opponents:
                self.assertEqual(actual[other], [i])
