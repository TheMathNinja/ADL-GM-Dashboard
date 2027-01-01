import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import collect_live_bonus as live
import mfl_budget as budget
from build_weekly_matchups import MatchupCollector

class DirectoryTest(unittest.TestCase):
    def read(self, collector, responses):
        clock=[0]
        def wait(seconds):
            clock[0]+=seconds
        def read(opener, req, timeout):
            return budget._public_read({'kind':'players'},timeout)
        with patch.object(live,'guarded_open',side_effect=read), patch.object(budget,'_control',side_effect=responses) as control, patch.object(budget,'_workload',return_value='essential'), patch.object(live.time,'sleep',side_effect=wait), patch.object(live.time,'monotonic',side_effect=lambda:clock[0]):
            result=collector.get('players','&DETAILS=1',ttl=21600)
            self.assertIs(collector.get('players','&DETAILS=1',ttl=21600),result)
            self.assertEqual(control.call_count,2)
            self.assertGreaterEqual(clock[0],15)
            self.assertEqual(result['player'][0]['id'],'42')
    def test_batch_waits_for_shared_directory_and_reuses_it(self):
        for league in ('ADL','FAFL'):
            self.read(MatchupCollector(league,2026),[15000,b'{"players":{"player":[{"id":"42"}]}}'])
    def test_live_watch_and_long_holds_still_defer(self):
        for cls,wait in [(live.Collector,15000),(MatchupCollector,60000)]:
            obj=cls('FAFL',2026)
            with self.assertRaisesRegex(budget.CoordinationError,'Public reference deferred'):
                self.read(obj,[wait])
            self.assertFalse(obj.cache)
    def test_invalid_stays_blocked(self):
        with self.assertRaisesRegex(budget.CoordinationError,'Invalid public reference'):
            self.read(MatchupCollector('ADL',2026),[b'{"players":{"player":[]}}'])
