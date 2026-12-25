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
