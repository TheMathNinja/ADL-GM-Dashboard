import sys, unittest
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from chi_reconcile_shared import reconcile

class Test(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,31,5,tzinfo=timezone.utc)
        self.player=dict(id='1',name='fixture',team='JAC',position='LB',kickoff=1799000000000,injury='Q',state='estimate-unavailable')
        self.targets=dict(week=17,season=2026,sourceUpdatedAt='2026-12-31T04:47:02Z',players=[self.player])
        row=dict(self.player,source='News-based estimate',percent=70,rationale='example',sources=[dict(title='test')],updatedAt='2026-12-31T02:00:00Z')
        self.s=dict(self.targets,sourceUpdatedAt='2026-12-31T03:01:03Z',generatedAt='2026-12-31T04:41:30Z',players={'1':row})
        self.writes=0
        self.reads=0

    def req(self,endpoint,query='',value=None):
        if value:
            self.writes+=1
            self.assertEqual(value['players'][0]['reviewedAt'],'2026-12-31T02:00:00Z')
            self.s=dict(self.s,generatedAt=value['generatedAt'],sourceUpdatedAt=self.targets['sourceUpdatedAt'])
            raise TimeoutError()
        self.reads+=1
        if query=='&targets=all':return self.targets
        if query=='&view=shared':return dict(snapshot=self.s)
        return dict(week=17,season=2026,shared=self.s)

    def test_lost_response_checked_once(self):
        reconcile(self.req,self.now)
        self.assertEqual(self.writes,1)

    def test_concurrent_review(self):
        def competing(*args,**kwargs):
            if self.reads==4:self.s=dict(self.s,generatedAt=self.now.isoformat())
            return self.req(*args,**kwargs)
        with self.assertRaisesRegex(ValueError,'Concurrent'):reconcile(competing,self.now)
        self.assertFalse(self.writes)

    def test_changed_designation(self):
        self.player['injury']='O'
        with self.assertRaisesRegex(ValueError,'No supported'):reconcile(self.req,self.now)
        self.assertFalse(self.writes)

    def test_rejected_write_is_redacted_and_checked_once(self):
        from urllib.error import HTTPError
        import io, contextlib
        for body in (b'{"code":"TARGET_SOURCE_UNAVAILABLE","source":"injuries","error":"PRIVATE"}',
                     b'<html>PRIVATE</html>'):
            self.writes=0
            def blocked(*args,**kwargs):
                if kwargs.get('value'):
                    self.writes+=1
                    raise HTTPError('PRIVATE',503,'PRIVATE',{},io.BytesIO(body))
                return self.req(*args,**kwargs)
            output=io.StringIO()
            with contextlib.redirect_stdout(output),self.assertRaises(SystemExit):
                reconcile(blocked,self.now)
            self.assertEqual(self.writes,1)
            self.assertNotIn('PRIVATE',output.getvalue())
            self.assertIn('HTTP 503',output.getvalue())
            if body.startswith(b'{'):
                self.assertIn('TARGET_SOURCE_UNAVAILABLE injuries',output.getvalue())
