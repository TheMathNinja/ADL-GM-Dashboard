import unittest
from scripts.check_ext_rosters import changed


class RosterCheck(unittest.TestCase):
    def setUp(self):
        teams = [{"id": str(i), "name": f"Club {i}"} for i in range(32)]
        self.league = {"league": {"franchises": {"franchise": teams}}}
        self.rows = [dict(franchise_name=t["name"], player_id="1", prev_salary="2.10",
                          prev_years="1", contract="UFA", roster_status="Active") for t in teams]
        self.clubs = [dict(id=t["id"], player=[dict(id="1", salary="2.1", contractYear="1",
                      contractInfo="UFA", status="ROSTER")]) for t in teams]

    def check(self):
        return changed(self.rows, self.league, {"rosters": {"franchise": self.clubs}})

    def test_unchanged_and_same_count_changes(self):
        self.clubs.reverse()
        self.assertFalse(self.check())
        for field, value in dict(id="2", salary="3", contractYear="2",
                                 contractInfo="EXT", status="TAXI_SQUAD").items():
            with self.subTest(field=field):
                player = self.clubs[0]["player"][0]
                original = player[field]
                player[field] = value
                self.assertTrue(self.check())
                player[field] = original

    def test_partial_feed(self):
        self.clubs.pop()
        with self.assertRaises(ValueError):
            self.check()


class ReadRecovery(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from scripts import check_ext_rosters as checker
        self.fetch = checker.fetch
        self.open = self.enterContext(patch.object(checker, 'urlopen'))
        self.sleep = self.enterContext(patch.object(checker.time, 'sleep'))

    def test_timeout_and_gateway(self):
        from io import BytesIO
        from urllib.error import HTTPError, URLError
        self.open.side_effect = [URLError(TimeoutError()), HTTPError('', 503, '', {}, None),
                                 BytesIO(b'{"league":{"id":"60206"}}')]
        self.assertEqual(self.fetch(2026, 'league')['league']['id'], '60206')
        self.assertIn('www46.myfantasyleague.com', self.open.call_args_list[1].args[0])
        self.assertEqual(self.sleep.call_count, 2)

    def test_exhaustion(self):
        self.open.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.fetch(2026, 'rosters')
        self.assertEqual(self.open.call_count, 4)
        self.assertEqual(self.sleep.call_count, 3)

    def test_denials_and_backoff(self):
        from urllib.error import HTTPError
        for code in (401, 403, 429, 503):
            headers = {'Retry-After': '120'} if code == 503 else {}
            self.open.side_effect = HTTPError('', code, '', headers, None)
            with self.assertRaises(HTTPError):
                self.fetch(2026, 'rosters')
        self.sleep.assert_not_called()

    def test_wrong_league(self):
        from io import BytesIO
        self.open.return_value = BytesIO(b'{"league":{"id":"22686"}}')
        with self.assertRaises(ValueError):
            self.fetch(2026, 'league')
        self.sleep.assert_not_called()
