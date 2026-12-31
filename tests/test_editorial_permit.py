import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import weekly_matchup_stakes as stakes
from mfl_budget import CoordinationError


class Editorial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.root / 'docs/bonus-games/matchups'
        folder.mkdir(parents=True)
        (folder/'index.json').write_text(json.dumps(dict(league='ADL', season=2026, currentWeek=16)))
        self.path = folder/'stakes.json'
        self.row = dict(week=16, team_a='HOU', team_b='BUF', blurb='Official')
        self.data = dict(league='ADL', season=2026, gamesOfTheWeek=[self.row], weeks={})
        self.denied = CoordinationError('MFL coordinator unavailable; request withheld')

    def run_build(self, *results):
        self.path.write_text(json.dumps(self.data))
        with patch.object(stakes, 'guarded_open', side_effect=results):
            return stakes.build(self.root, 'ADL', 2026)

    def test_current_only(self):
        self.assertEqual(self.run_build(self.denied), self.data)
        with self.assertRaises(CoordinationError):
            self.run_build(CoordinationError('MFL Actions secret missing; request withheld'))
        page = b'<img alt="ADL Game of the Week, Week 16: DAL at PHI - New">'
        self.assertEqual(self.run_build(io.BytesIO(page))['gamesOfTheWeek'][0]['team_a'], 'DAL')

    @patch('time.sleep')
    def test_stale_and_invalid(self, sleep):
        for change in [dict(week=15), dict(team_a=''), dict(team_b='HOU')]:
            self.data['gamesOfTheWeek'] = [dict(self.row, **change)]
            with self.assertRaises(CoordinationError):
                self.run_build(self.denied, self.denied)
            self.assertEqual(json.loads(self.path.read_text()), self.data)
        self.assertEqual(sleep.call_count, 3)

    @patch('time.sleep')
    def test_permit_503_keeps_verified_selection_or_retries_missing_week(self, sleep):
        from mfl_budget import _PermitUnavailable
        outage = _PermitUnavailable('Permit service temporarily unavailable')
        self.assertEqual(self.run_build(outage), self.data)
        sleep.assert_not_called()
        self.data['gamesOfTheWeek'] = []
        page = b'<img alt="ADL Game of the Week, Week 16: DAL at PHI - New">'
        self.assertEqual(self.run_build(outage, io.BytesIO(page))['gamesOfTheWeek'][0]['team_a'], 'DAL')
        sleep.assert_called_once_with(65)
        with self.assertRaises(_PermitUnavailable):
            self.run_build(outage, outage)
        with self.assertRaises(CoordinationError):
            self.run_build(CoordinationError(str(outage)))

class ChampionshipBanner(unittest.TestCase):
    def test_official_super_bowl(self):
        for league, teams in [('ADL', ('WAS','BUF')), ('FAFL', ('PHI','LAC'))]:
            parser = stakes.GameOfTheWeekBanner(league)
            parser.feed(f'<img alt="{league} Game of the Week, Week 17 Super Bowl: {teams[0]} vs. {teams[1]} — A &amp; B">')
            self.assertEqual(parser.selection, dict(week=17, team_a=teams[0],team_b=teams[1],blurb='A & B'))
        for prefix in ('FAFL Game of the Week, Week 17 Super Bowl','ADL Game of the Week, Week 17 Preview'):
            parser = stakes.GameOfTheWeekBanner('ADL')
            parser.feed(f'<img alt="{prefix}: A vs. B — Other">')
            self.assertIsNone(parser.selection)
