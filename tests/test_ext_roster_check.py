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
