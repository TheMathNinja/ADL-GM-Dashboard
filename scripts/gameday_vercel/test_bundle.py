"""Run in a fresh interpreter per prepared league directory."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

if __name__ == '__main__':
    sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve() / 'api'))
    import forecast as f

@unittest.skipUnless(__name__ == "__main__", "requires prepared league directory")
class Bundle(unittest.TestCase):
    def setUp(self):
        self.version = (2026, 16, 'release')
        self.data = {'clockDiagnostics': {'mflCheckedAt': 'stamp'}}
        self.job = Mock()
        self.job.result.return_value = self.data
        self.job.done.return_value = True
        f.pending = self.version, self.job

    def test_history_not_required(self):
        f.pending = None
        with patch.object(f, 'current_refresh', return_value=self.data), patch.object(f.workers, 'submit') as submit:
            self.assertIs(f.refresh(self.version, Mock(), None), self.data)
            submit.assert_not_called()

    def test_unverified_score_rejected(self):
        import io, json
        stamp = '2020-01-01T00:00:00+00:00'
        sample = dict(league=f.LEAGUE, season=2026, week=16, scoresCheckedAt=stamp,
                      lineupsCheckedAt=stamp, rostersCheckedAt=stamp, checkedAt=stamp)
        with patch.object(f.Collector,'get', side_effect=TimeoutError), patch.object(
                f,'urlopen',return_value=io.BytesIO(json.dumps(sample).encode())):
            with self.assertRaisesRegex(ValueError, 'Delayed relay'):
                f.current_scores(f.LEAGUE,2026,16)

    def test_injury_and_sharks(self):
        p=dict(id='1',projectionSource='Fantasy Sharks',pregameProjection=9)
        f.apply_reports(p,{'injuries':{'1':{'status':'Out'}}})
        self.assertEqual(p['calibratedPregameProjection'],0)
        f.apply_reports(p,{'injuries':{},'projectedScores':{'1':{'score':'8.4'}}})
        self.assertEqual(p['pregameProjection'],8.4)
        self.assertEqual(p['injuryStatus'],'')

    def test_late_once(self):
        with patch.object(f, 'age', return_value=8), patch.object(f.workers, 'submit') as submit:
            self.assertEqual(f.refresh(self.version, None, None), self.data)
            self.assertIsNone(f.pending)
            submit.assert_not_called()

    def test_expired(self):
        with patch.object(f, 'age', return_value=31):
            with self.assertRaises(ValueError):
                f.fresh_result(self.job, 0)

    def test_no_duplicate_after_timeout(self):
        self.job.done.return_value = False
        self.job.result.side_effect = [TimeoutError(), self.data]
        with patch.object(f, 'age', return_value=5), patch.object(f, 'recover', side_effect=ValueError), patch.object(f.workers, 'submit') as submit:
            self.assertEqual(f.refresh(self.version, None, None), self.data)
            submit.assert_not_called()
            self.assertLessEqual(self.job.result.call_args.kwargs['timeout'], 20)

    def test_new_publication(self):
        with patch.object(f, 'age', return_value=5), patch.object(f.workers, 'submit', return_value=Mock(result=lambda timeout:self.data)):
            f.refresh((2026,16,'new'), None, None)
            self.job.result.assert_not_called()

if __name__ == '__main__':
    unittest.main()
