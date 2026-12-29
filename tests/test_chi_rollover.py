import unittest
from datetime import datetime
from scripts.chi_rollover import ensure_week


class Rollover(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-29T05:10:00+00:00")
        self.targets = dict(season=2026, week=17, sourceUpdatedAt=self.now.isoformat(), players=[dict(id="1")])
        self.ready = dict(self.targets, players={"1": {"percent": 75}}, generatedAt=self.now.isoformat())
        self.snapshot = None
        self.writes = []

    def request(self, endpoint, query="", value=None):
        if value:
            self.writes.append(value)
            self.snapshot = self.ready
        elif query == "&targets=all":
            return self.targets
        elif endpoint == "play-probabilities":
            return dict(shared=self.snapshot)
        return dict(snapshot=self.snapshot)

    def test_rollover_and_repeat(self):
        ensure_week(self.request, self.now)
        ensure_week(self.request, self.now)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.writes[0]["players"], [])
        self.assertEqual(self.writes[0]["week"], 17)

    def test_concurrent_review(self):
        def race(endpoint, query="", value=None):
            result = self.request(endpoint, query, value)
            if endpoint == "play-probabilities":
                self.snapshot = self.ready
            return result
        ensure_week(race, self.now)
        self.assertFalse(self.writes)

    def test_incomplete_or_old(self):
        self.snapshot = dict(self.ready, week=16)
        with self.assertRaises(ValueError):
            ensure_week(self.request, self.now)
        self.targets["players"] = []
        with self.assertRaises(ValueError):
            ensure_week(self.request, self.now)
        self.assertFalse(self.writes)

    def test_lost_receipt(self):
        def lost(endpoint, query="", value=None):
            result = self.request(endpoint, query, value)
            if value:
                raise TimeoutError()
            return result
        ensure_week(lost, self.now)
        self.assertEqual(len(self.writes), 1)

    def test_injury_success_does_not_certify_lineup(self):
        import io
        from contextlib import redirect_stdout
        self.snapshot = self.ready
        output = io.StringIO()
        def read(endpoint, query="", value=None):
            if endpoint == 'weekly-projections':
                self.assertEqual(query,'&snapshot=1')
                return dict(snapshot=dict(week=16,season=2026))
            return self.request(endpoint,query,value)
        with redirect_stdout(output):
            ensure_week(read,self.now)
        self.assertIn('::warning::Lineup Pro — Week 17 forecasts unverified for ADL, FAFL',output.getvalue())
        self.assertFalse(self.writes)
