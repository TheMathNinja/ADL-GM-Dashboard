import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import pregame_matchups as pm

spec = json.loads((Path(__file__).parent/'fixtures/pregame.json').read_text())


class PregameTests(unittest.TestCase):
    def test_position_ranks(self):
        meta = {pid: dict(position=pos) for pid, pos in spec['positions'].items()}
        self.assertEqual(pm.player_ranks(spec['scores'], meta), spec['ranks'])

    def test_weather(self):
        games = pm.schedule_report('<a href="http://www.weather.com/weather/tenday/l/USPA1276">Weather</a>'
                                   'W=15&amp;MATCHUP=SEA,PHI</tr>(Dome) W=15&amp;MATCHUP=SFO,LAC</tr>')
        self.assertEqual(games['15']['SEA'], spec['game'])
        self.assertEqual(games['15']['PHI'][0], 'SEA')
        self.assertEqual(games['15']['LAC'], ['SFO', 'Dome'])

    def test_allowed(self):
        rows = ['>QB Tot</a>']
        for i, team in enumerate(sorted(pm.MFL_TEAMS)):
            rows.append(f'TEAM={team}&POS=QB<td class="points">{i}</td><td class="points">{32-i}</td></tr>')
        self.assertEqual(pm.allowed_report(''.join(rows))[min(pm.MFL_TEAMS)]['QB'], spec['allowedExample'])
        with self.assertRaises(ValueError):
            pm.allowed_report(''.join(rows[:-1]))

    def test_allowed_ties(self):
        groups = {'WR': {'HOU': (10, 5), 'JAC': (10, 10), 'BUF': (15, 5)}}
        self.assertEqual(pm.ranked(groups, highest_first=False),
                         {('HOU','WR'): [1,1], ('JAC','WR'): [1,3], ('BUF','WR'): [3,1]})
