import io, json, os, sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import write_mfl as m

class EditorTest(unittest.TestCase):
    def exercise(self, forms, wrong=False, league="FAFL"):
        sessions, writes = [], []
        class Client:
            def open(self, req, *args, **kwargs):
                if isinstance(req,str):
                    sessions.append(self)
                    return io.BytesIO(b'<status MFL_USER_ID="fixture"/>')
                if req.data:
                    writes.append(req.data)
                    return io.BytesIO(b'Week 15 Schedule Saved')
                if 'export?' in req.full_url:
                    games=[dict(franchise=[dict(id=f'{k:04}'),dict(id='BYE')]) for k in range(1,33)] if writes else []
                    return io.BytesIO(json.dumps(dict(schedule=dict(weeklySchedule=dict(week=15,matchup=games)))).encode())
                if 'csetup?' in req.full_url:
                    return io.BytesIO(forms.pop(0))
                return io.BytesIO(b'')
        plan=dict(league=league,leagueId=m.HOSTS[league][1],season=2026,week=15,officialThroughWeek=14,
                  games=[],byes=[f'{k:04}' for k in range(1,33)])
        with patch.dict(os.environ,MFL_USERNAME='test',MFL_PASSWORD='test'),patch.object(m.time,'sleep'),patch.object(m.urllib.request,'build_opener',side_effect=ClientFactory(Client)),patch.object(m.urllib.request,'urlopen',return_value=io.BytesIO(b'{"nflSchedule":{"week":15,"matchup":[{"kickoff":4102444800}]}}')):
            if wrong:
                with self.assertRaises(RuntimeError):m.sync(plan)
            else:m.sync(plan)
        return len(sessions),len(writes)

    form=b'<form action="csetup" method="post" name="sched"><input type="hidden" name="LEAGUE_ID" value="22686"><input type="hidden" name="W" value="15"><input type="hidden" name="C" value="WEEKSCHED"><input type="hidden" name="ROWS" value="32"></form>'
    def test_incomplete_session_recovered_once_before_write(self):
        self.assertEqual(self.exercise([b'',b'',self.form]),(2,1))
    def test_adl_recovers_once_before_write(self):
        form = self.form.replace(b'22686', b'60206')
        self.assertEqual(self.exercise([b'', b'', form], league='ADL'), (2, 1))

    def test_refuse_denial_and_wrong_target(self):
        self.assertEqual(self.exercise([b'403 Forbidden'],True),(1,0))
        self.assertEqual(self.exercise([self.form.replace(b'22686',b'60206')],True),(1,0))
        self.assertEqual(self.exercise([b'']*3,True),(2,0))

def ClientFactory(cls):
    return lambda *args: cls()
