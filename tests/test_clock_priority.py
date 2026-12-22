import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from collect_live_bonus import game_clock, player_projection, starter_progress, record_clock_observation


class ClockPriority(unittest.TestCase):
    def test_mahomes_stalled_mfl(self):
        game = dict(state='in', period=3, clock=369, nflGame='KCC|NEP')
        players = []
        for team, raw in [('KCC',1572), ('NEP',1200)]:
            p = player_projection(dict(id='1',score=2.4,gameSecondsRemaining=raw),
                                  {'1':dict(team=team)}, {'1':36}, {team:game})
            self.assertEqual((p['seconds'],p['projectionSeconds'],p['gameStatus']), (1269,1269,'3Q 6:09'))
            self.assertAlmostEqual(p['liveProjection'], 2.4+36*1269/3600)
            players.append(p)
        self.assertEqual(starter_progress(players)['seconds'],2538)
        diag={'games':{}}
        record_clock_observation(diag,players[0],1269,game)
        self.assertIn('ESPN clock',next(iter(diag['games']['KCC|NEP']['observations'])))

    def test_unusable_espn(self):
        for clock in [None,-1,901,float('nan'),'bad']:
            self.assertEqual(game_clock(1572,dict(state='in',period=3,clock=clock)),(1572,'3Q 11:12'))
        self.assertEqual(game_clock(1572), (1572,'3Q 11:12'))
        self.assertEqual(game_clock(1572,dict(state='in',period=5,clock=620)), (1572,'3Q 11:12'))
        self.assertEqual(game_clock(1572,dict(state='in',period=2,clock=0,halftime=True)), (1800,'Halftime'))
        self.assertEqual(game_clock(1572,dict(state='in',period=4,clock=0,scores=[20,20])), (0,'Awaiting OT'))
