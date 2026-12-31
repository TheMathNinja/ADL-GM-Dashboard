import sys, unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from chi_snapshot_check import check

class Check(unittest.TestCase):
    def test_read_only(self):
        now=datetime(2026,12,27,5,tzinfo=timezone.utc)
        d=dict(season=2026,week=16,sourceUpdatedAt=now.isoformat())
        targets=dict(d,players=[dict(id='1',team='JAC')])
        shared=dict(d,generatedAt=now.isoformat(),players={'1':dict(team='JAC')})
        for row in [shared,dict(shared,players={}),dict(shared,sourceUpdatedAt='2026-12-26T10:00:00Z'),dict(shared,players={'1':dict(team='DAL')})]:
            read=Mock(side_effect=[targets,dict(snapshot=row),dict(d,shared=row)])
            if row==shared:
                check(read,now)
            else:
                with self.assertRaises(SystemExit):
                    check(read,now)
            self.assertTrue(all(len(c.args)==2 and not c.kwargs for c in read.call_args_list))

class ExtraPlayers(unittest.TestCase):
    def test_removed_target_must_disappear(self):
        from chi_injury_report import verify_shared
        t='2026-12-31T03:00:00Z'
        d=dict(week=17,season=2026,generatedAt=t,sourceUpdatedAt=t)
        targets=dict(d,players=[dict(id='1',team='JAC')])
        shared=dict(d,players={'1':{'team':'JAC'},'2':{'team':'DAL'}})
        with self.assertRaisesRegex(RuntimeError,'target set mismatch'):
            verify_shared(targets,shared,dict(shared=shared),t)
