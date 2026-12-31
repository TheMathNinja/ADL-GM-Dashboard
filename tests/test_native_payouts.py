import json
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_payouts import build_snapshot, participant_rows, clinched_ladder_winners
from nfl_teams import CONTRACT, MFL_TEAMS, mfl_team, provider_team


class NativePayoutTests(unittest.TestCase):
    def setUp(self):
        self.rules = json.loads((ROOT / 'config/payouts.json').read_text())

    def test_weekly_payouts_order_and_dependencies_are_independent_of_step_labels(self):
        workflow = (ROOT / '.github/workflows/refresh_extension_calculator.yml').read_text(encoding='utf-8')
        required = ['playoffs', 'payouts', 'bracket', 'payouts_postseason', 'require_quarterly_forecasts']
        steps = {}
        for step in re.split(r'^      - ', workflow, flags=re.MULTILINE)[1:]:
            match = re.search(r'^        id: (\w+)\s*$', step, flags=re.MULTILINE)
            if match and match[1] in required:
                self.assertNotIn(match[1], steps)
                steps[match[1]] = step
        self.assertEqual(list(steps), required)
        self.assertIn("steps.playoffs.outcome == 'success'", steps['payouts'])
        self.assertIn("steps.bracket.outcome == 'success'", steps['payouts_postseason'])
        self.assertIn('test "$PLAYOFF_RESULT" = success', steps['require_quarterly_forecasts'])
        self.assertIn('test "$BONUS_RESULT" = success', steps['require_quarterly_forecasts'])

    def test_ties_preserve_the_full_prize_and_keep_adjustments_separate(self):
        scores = {(name, 1): [1, 1, 1, 2] for name, _, _ in self.rules['teams']}
        with (patch('build_payouts.load_scores', return_value=(scores, 1)),
              patch('build_payouts.certified_qualifiers', return_value=(set(), 'proof'))):
            snapshot, _, _ = build_snapshot(ROOT, self.rules['league'], self.rules['season'], 1)
        self.assertEqual({team['code'] for team in snapshot['teams']}, MFL_TEAMS)
        prize = self.rules['prizes'][19][1]
        self.assertEqual(snapshot['totals']['earned'], 2 * prize)
        self.assertEqual(snapshot['totals']['hostingFee'], self.rules['hostingFee'])
        self.assertEqual(sum(team['earned'] for team in snapshot['teams']), 2 * prize)
        for team in snapshot['teams']:
            self.assertEqual(team['earned'], prize / 16)
            self.assertEqual(team['adjustment'], self.rules['adjustments'].get(team['code'], 0))
            self.assertEqual(team['payout'], team['earned'] + team['adjustment'])
            self.assertEqual(team['adjustmentNote'], self.rules['adjustmentNotes'].get(team['code']))
        self.assertEqual(len(snapshot['awards']), 23)
        self.assertEqual(sum(row['settled'] for row in snapshot['prizes']), 1)
        self.assertEqual(snapshot['awards'][1]['winners'], [[] for _ in range(8)])

    def test_only_certified_participants_are_paid_and_ranked_by_all_play(self):
        teams = self.rules['teams']
        nfc = [code for _, code, conf in teams if conf == 'NFC']
        afc = [code for _, code, conf in teams if conf == 'AFC']
        score_for = {nfc[0]: 70, nfc[1]: 40, nfc[2]: 90, afc[0]: 60}
        scores = {(name, 1): [0, 0, 100, score_for.get(code, 10)] for name, code, _ in teams}
        qualified = {nfc[0], nfc[1], afc[0]}
        self.assertEqual(participant_rows(teams, scores, 1, qualified)[:3],
                         [[nfc[0], afc[0]], [nfc[1], ''], ['', '']])
        with (patch('build_payouts.load_scores', return_value=(scores, 1)),
              patch('build_payouts.certified_qualifiers', return_value=(qualified, 'proof'))):
            snapshot, _, _ = build_snapshot(ROOT, self.rules['league'], self.rules['season'], 1)
        first, second, third = snapshot['prizes'][7:10]
        self.assertEqual(first['recipients'], {'NFC': [nfc[0]], 'AFC': [afc[0]]})
        self.assertEqual(second['recipients'], {'NFC': [nfc[1]], 'AFC': []})
        self.assertTrue(first['settled'])
        self.assertFalse(second['settled'])
        self.assertFalse(third['settled'])
        prize = self.rules['prizes'][7][1]
        self.assertEqual(next(t['earned'] for t in snapshot['teams'] if t['code'] == nfc[1]), prize)

    def test_ladder_clinch_is_independent_and_requires_a_locked_lead(self):
        def final(conf, wins):
            pair = [row for row in self.rules['teams'] if row[2] == conf][:2]
            names = [row[0] for row in pair]
            return dict(week=17, title='Consolation Game 1', conference=conf,
                        teams=[dict(name=name) for name in names],
                        series=dict(startWeek=17-sum(wins), priorWins=dict(zip(names, wins))))
        teams = self.rules['teams']
        nfc, afc = [[row[1] for row in teams if row[2] == c] for c in ('NFC', 'AFC')]
        for record in [(0, 0), (1, 0), (1, 1), (2, 1)]:
            bracket = dict(completedWeek=16, games=[final('AFC', (0, 2)), final('NFC', record)])
            self.assertEqual(clinched_ladder_winners(bracket, teams), ['', afc[1]])
        bracket['games'][1] = final('NFC', (2, 0))
        self.assertEqual(clinched_ladder_winners(bracket, teams), [nfc[0], afc[1]])
        bracket['games'][0]['series']['startWeek'] = 17
        bracket['games'][1]['series']['priorWins'] = {'other': 2}
        self.assertEqual(clinched_ladder_winners(bracket, teams), ['', ''])
        bracket = dict(completedWeek=15, games=[final('AFC', (2, 0))])
        self.assertEqual(clinched_ladder_winners(bracket, teams), ['', ''])

    def test_all_team_codes_and_provider_round_trips(self):
        for code in MFL_TEAMS:
            for provider in CONTRACT['providers']:
                self.assertEqual(mfl_team(provider_team(code, provider), strict=True), code)
        for alias, code in CONTRACT['aliases'].items():
            self.assertEqual(mfl_team(alias, strict=True), code)
        self.assertEqual(mfl_team('FA', strict=True), 'FA')
        self.assertIsNone(mfl_team(None, strict=True))
        self.assertEqual(mfl_team('', strict=True), '')
        with self.assertRaises(ValueError):
            mfl_team('UNKNOWN', strict=True)


if __name__ == '__main__':
    unittest.main()
