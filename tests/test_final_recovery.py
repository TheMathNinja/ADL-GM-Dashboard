import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from collect_live_bonus import Collector, game_clock, player_projection


class FinalRecovery(unittest.TestCase):
    def test_weekly_and_daily_feed_outage(self):
        collector = Collector('FAFL', 2026)
        game = dict(kickoff=1797556500, gameSecondsRemaining='0', team=[dict(id='LAC'),dict(id='SFO')])
        with patch.object(collector, 'get', return_value={'matchup':[game]}), patch('urllib.request.urlopen', side_effect=TimeoutError):
            states = collector.game_states(15)
            p = player_projection(dict(id='1',score=46.1,gameSecondsRemaining=0),{'1':dict(team='SFO',position='QB')},{'1':35.6},states)
            self.assertEqual((p['gameStatus'],p['projectionSeconds'],p['liveProjection']), ('Final',0,46.1))
            self.assertEqual(game_clock(0,collector.game_states(16)['SFO'])[1],'Awaiting final status')
            game['kickoff'] += 86400
            self.assertEqual(game_clock(0,collector.game_states(15)['LAC'])[1],'Awaiting final status')

    def test_verified_result_outlives_scoreboard_cache(self):
        c = Collector('ADL',2026)
        game = dict(nflGame='BUF|MIA',kickoff=12345)
        c.restore_finals(9,{'BUF':dict(game,period=4,state='post',completed=True,scores=[20,17],scoreboard=[dict(team='BUF',score=20),dict(team='MIA',score=17)])})
        saved = c.restore_finals(9,{'MIA':dict(game,gameSide=-1)})['MIA']
        self.assertEqual(game_clock(0,saved)[1],'Final')
        self.assertEqual(saved['gameSide'],-1)
        self.assertEqual(game_clock(0,dict(period=4,state='in',clock=0,scores=[20,20]))[1],'Awaiting OT')
