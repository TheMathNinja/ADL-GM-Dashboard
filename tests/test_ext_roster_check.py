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
        from scripts.mfl_budget import Budget
        clock = [0.]
        def advance(delay):
            clock[0] += delay
        budget = Budget(clock=lambda: clock[0], sleep=advance)
        self.addCleanup(budget.db.close)
        self.enterContext(patch.object(checker, 'guarded_open', budget.open))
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


class PendingTerms(unittest.TestCase):
    def setUp(self):
        self.case = RosterCheck()
        self.case.setUp()
        self.player = dict(id="14247", salary="", contractYear="1", status="ROSTER")
        self.case.clubs[0]["player"].append(self.player)

    def test_pending_then_corrected(self):
        for salary, years in [("", "1"), ("  ", "1"), (None, "1"), ("2.10", ""), ("2.10", None)]:
            self.player.update(salary=salary, contractYear=years)
            self.assertFalse(self.case.check())
        self.player.update(salary="2.10", contractYear="1")
        self.assertTrue(self.case.check())

    def test_other_copy_still_compared(self):
        self.case.clubs[17]["player"][0]["id"] = "14247"
        self.case.rows[17]["player_id"] = "14247"
        self.assertFalse(self.case.check())
        self.case.clubs[17]["player"][0]["salary"] = "5.47"
        self.assertTrue(self.case.check())

    def test_invalid_and_incomplete_feeds_fail(self):
        for bad in ("NaN", "Infinity", "unknown"):
            self.player["salary"] = bad
            with self.assertRaises(ValueError):
                self.case.check()
        self.player["salary"] = ""
        self.case.clubs[0]["player"] = [self.player]
        with self.assertRaises(ValueError):
            self.case.check()

class CoordinatorRecovery(unittest.TestCase):
    def test_retry_only_withheld_permit(self):
        import io
        from unittest.mock import patch
        from scripts import check_ext_rosters as check
        error = check.CoordinationError
        down = error("MFL coordinator unavailable; request withheld")
        for failure in [down, error("MFL permit deadline exceeded; request withheld"),
                        error("MFL Actions secret missing; request withheld")]:
            with patch.object(check, "guarded_open", side_effect=[failure, down]) as guarded, patch.object(check.time, "sleep") as sleep:
                with self.assertRaises(error):
                    check.fetch(2026, "league")
                self.assertEqual(guarded.call_count, 2 if failure is down else 1)
                self.assertEqual(sleep.call_count, 1 if failure is down else 0)
        with patch.object(check, "guarded_open", side_effect=[down, io.BytesIO(b'{"league":{"id":"60206"}}')]), patch.object(check.time, "sleep") as sleep:
            self.assertEqual(check.fetch(2026, "league")["league"]["id"], "60206")
            sleep.assert_called_once_with(65)

class RegionalFeed(unittest.TestCase):
    def test_direct_read(self):
        from unittest.mock import patch
        from io import BytesIO
        from scripts import check_ext_rosters as c
        for feed in ('league','rosters'):
            with patch.object(c,'guarded_open',return_value=BytesIO(b'{"league":{"id":"60206"}}')) as send:
                c.fetch(2026,feed)
                self.assertEqual(send.call_args.args[1],f'https://www46.myfantasyleague.com/2026/export?TYPE={feed}&L=60206&JSON=1')
