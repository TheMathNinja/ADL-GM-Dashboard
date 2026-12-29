import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import collect_live_bonus as c


class KickoffTests(unittest.TestCase):
    def test_locked_inputs_live_totals_and_reschedule(self):
        league = 'ADL'
        collector = c.Collector(league,2026)
        rows = [dict(id='s',status='starter',score='0',gameSecondsRemaining='3600'),
                dict(id='b',status='nonstarter',score='0',gameSecondsRemaining='3600')]
        clubs = [dict(id=f'{i:04}',score='0',players=dict(player=rows)) for i in range(1,33)]
        game = dict(state='pre',kickoff=100,nflGame='DEN|LAC')
        collector.game_states=lambda week:{'DEN':game}
        collector.scoring_details=lambda *args:{}
        data=dict(liveScoring=dict(week=1,franchise=clubs),
            league=dict(starters=dict(count='1',iop_starters='0',idp_starters='1',position=[dict(name='LB',limit='1')])),
            players=dict(player=[dict(id=p['id'],name=p['id'],position='LB',team='DEN') for p in rows]),
            rosters=dict(franchise=[dict(id=f['id'],player=[dict(id=p['id'],status='ROSTER') for p in rows]) for f in clubs]),
            projectedScores=dict(week=1,playerScore=[dict(id='s',score='10'),dict(id='b',score='20')]),
            injuries=dict(week=1,injury=[]))
        calls=[]
        def get(kind,*args,**kwargs):
            calls.append(kind)
            return data[kind]
        collector.get=get
        cal=dict(id='test',positions={'LB':dict(intercept=0,slope=1)})
        with patch.object(c,'load_calibration',return_value=cal),patch.object(c,'get_submissions',return_value={}) as submissions, \
                patch('live_win_probability.add_probabilities',side_effect=lambda s,m:s):
            collector.kickoff_snapshot=collector.collect()
            game.update(state='in',period=1,clock=895)
            data['projectedScores']['playerScore'][0]['score']='99'
            collector.kickoff_snapshot=collector.collect()
            self.assertEqual(collector.kickoff_snapshot['teams'][0]['starters'][0]['pregameProjection'],10)
            rows[0].update(score='7')
            for club in clubs:
                club['score'] = '7'
            game.update(period=3,clock=0)
            collector.prior_ytd_ppg=lambda week: self.fail('Locked projections must bypass YTD calibration')
            calls.clear()
            result=collector.collect()
            self.assertTrue(result['metadataPaused'])
            self.assertFalse(set(calls)&{'projectedScores','rosters'})
            self.assertEqual(submissions.call_count,2)
            team=result['teams'][0]
            self.assertEqual((team['starters'][0]['id'],team['score'],team['seconds'],team['projectedScore']),('s',7,900,9.5))
            rows[0].update(score='7',status='nonstarter')
            rows[1].update(score='15',status='starter')
            # Reject stale totals before accepting the corrected MFL substitution.
            with self.assertRaisesRegex(ValueError, 'Incomplete or inconsistent MFL lineup'):
                c.verified_starters(rows, clubs[0])
            for club in clubs:
                club['score'] = '15'
            # MFL controls membership, while kickoff projections remain frozen.
            team = collector.collect()['teams'][0]
            self.assertEqual([p['id'] for p in team['starters']], ['b'])
            self.assertEqual((team['score'], team['seconds'], team['projectedScore']), (15, 900, 20))
            self.assertEqual(team['starters'][0]['pregameProjection'], 20)
            self.assertEqual(submissions.call_count, 2)
            collector.prior_ytd_ppg=lambda week:{}
            game.update(state='pre',kickoff=200)
            result=collector.collect()
            self.assertFalse(result['metadataPaused'])
            self.assertEqual(result['teams'][0]['starters'][0]['id'],'b')
            self.assertIn('projectedScores',calls)
            self.assertIn('rosters',calls)
            self.assertEqual(submissions.call_count,3)
