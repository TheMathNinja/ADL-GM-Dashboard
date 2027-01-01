import sys, unittest
from pathlib import Path
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from chi_read_recovery import guarded

def error(code,headers=None):
    return HTTPError('https://example.invalid',code,'',headers or {},None)

@patch('chi_read_recovery.time.sleep')
class Recovery(unittest.TestCase):
    def test_targets_then_readback(self,sleep):
        op=Mock(side_effect=[error(500),error(500),42,error(503),43,error(500)])
        read=guarded(op)
        self.assertEqual(read('news','&targets=all'),42)
        self.assertEqual(read('feed'),43)
        with self.assertRaises(HTTPError):read('feed')
        self.assertEqual(sleep.call_args_list,[call(15),call(45),call(60)])

    def test_reserved_target_read_after_slow_source(self,sleep):
        endpoint='defensive-playing-news'
        retry=lambda: error(503,{'Retry-After':'60'})
        op=Mock(side_effect=[retry(),retry(),retry(),1,2,retry(),3,retry()])
        read=guarded(op)
        self.assertEqual(read(endpoint,'&targets=all'),1)
        self.assertEqual(read(endpoint,value={'week':17}),2)
        self.assertEqual(read(endpoint,'&targets=all'),3)
        with self.assertRaises(HTTPError):read(endpoint,'&targets=all')
        self.assertEqual(sleep.call_args_list,[call(60)]*4)
        self.assertEqual(op.call_args_list.count(call(endpoint,'',{'week':17})),1)

    def test_reserve_requires_write_and_time(self,sleep):
        endpoint='defensive-playing-news'
        for wrote in (True,False):
            op=Mock(side_effect=[1,error(503,{'Retry-After':'60'})])
            with patch('chi_read_recovery.time.monotonic',side_effect=[0,200,200]):
                read=guarded(op)
                read(endpoint,value={} if wrote else None)
                with self.assertRaises(HTTPError):read(endpoint,'&targets=all')
        sleep.assert_not_called()

    def test_no_replay(self,sleep):
        for exc in (error(500), TimeoutError()):
            op=Mock(side_effect=exc)
            with self.assertRaises(type(exc)):guarded(op)('news',value={})
            op.assert_called_once()
        sleep.assert_not_called()

    def test_backoff(self,sleep):
        for exc in (error(401),error(429),error(503,{'Retry-After':'180'}),ValueError()):
            with self.assertRaises(type(exc)):guarded(Mock(side_effect=exc))('news')
        sleep.assert_not_called()

    def test_publication_backoff_only_allows_readback(self,sleep):
        from chi_read_recovery import allow_readback
        self.assertTrue(allow_readback(error(503,{'Retry-After':'20'})))
        for delay in ('120','-1','tomorrow'):
            self.assertFalse(allow_readback(error(503,{'Retry-After':delay})))
        self.assertFalse(allow_readback(error(429,{'Retry-After':'5'})))
        self.assertTrue(allow_readback(error(409)))
        sleep.assert_called_once_with(20)

    def test_directory_backoff(self,sleep):
        op=Mock(side_effect=[error(503,{'Retry-After':'60'}),error(503,{'Retry-After':'60'}),42])
        self.assertEqual(guarded(op)('news','&targets=all'),42)
        self.assertEqual(sleep.call_args_list,[call(60),call(60)])
        for code,delay in [(503,'61'),(503,'bad'),(401,'60'),(429,'60')]:
            with self.assertRaises(HTTPError):
                guarded(Mock(side_effect=error(code,{'Retry-After':delay})))('news','&targets=all')
        self.assertEqual(sleep.call_count,2)

class SharedViews(unittest.TestCase):
    @patch('chi_read_recovery.time.sleep')
    def test_lag_and_persistent_failure(self, sleep):
        from chi_read_recovery import verified_snapshot
        date='2026-12-27T03:52:00Z'
        data=dict(week=16,season=2026,generatedAt=date,sourceUpdatedAt=date,players={'1':{'team':'JAC'}})
        targets=dict(data,players=[dict(id='1',team='JAC')])
        good=[dict(snapshot=data),dict(shared=data)]
        lag=[dict(snapshot=data),dict(shared={})]
        read=Mock(side_effect=lag+good)
        self.assertEqual(verified_snapshot(read,'status',targets,date,float('inf')),data)
        self.assertEqual(read.call_args_list,[call('status','&view=shared'),call('play-probabilities','&week=16&view=shared')]*2)
        read=Mock(side_effect=lag*3)
        with self.assertRaisesRegex(RuntimeError,'stale or inconsistent'):
            verified_snapshot(read,'status',targets,date,float('inf'))
        self.assertEqual(read.call_count,6)
