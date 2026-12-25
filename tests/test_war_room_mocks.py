"""Offline checks for PFN Player Projections and ADL draft eligibility filters."""
import unittest

from scripts.refresh_war_room_mocks import consensus


class MockBoardTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            ["Player", "Position", "School", "# of Mocks", "Avg Pick", "User ADP", "Pick Range"],
            ["Corner", "NB", "Ohio State", "3", "4.5", "1.0", "1–7"],
            ["Safety", "SAF", "Texas", "4", "4.5", "3.0", "2–8"],
            ["Rusher", "EDGE", "Indiana", "4", "4.5", "10.0", "1–9"],
            ["Blocker", "OT", "Florida", "4", "1.0", "2.0", "1–1"],
            ["Single", "WR", "Indiana", "1", "3.0", "5.0", "3–3"],
        ]
        self.rows.extend([f"Receiver {n}", "WR", "LSU", "2", str(n), "1.0", f"{n-1}–{n+1}"]
                         for n in range(10, 103))

    def test_rank_by_average_then_appearances_then_name(self):
        players = consensus(4, self.rows)
        self.assertEqual(len(players), 96)
        self.assertEqual([(p["name"], p["pos"]) for p in players[:3]],
                         [("Rusher", "DE"), ("Safety", "S"), ("Corner", "CB")])
        self.assertEqual(players[0]["avg"], 4.5)

    def test_reject_partial_duplicate_and_inconsistent_inputs(self):
        for rows in (self.rows[:-1], self.rows + self.rows[1:2],
                     self.rows + [["Other", "QB", "TCU", "2", "2.0", "3.0", "4–5"]]):
            with self.assertRaises(ValueError):
                consensus(4, rows)
