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

    def test_school_and_aliases_preserve_ranks_and_missing_values(self):
        from scripts.refresh_war_room_mocks import combine
        pfn = [dict(name="Ben Roberts", school="Texas Tech", pos="LB"),
               dict(name="Tae Johnson", school="Notre Dame", pos="S"),
               dict(name="Mock only", school="Ohio State", pos="WR")]
        board = [dict(name="Ben Roberts", school="Michigan State", pos="DT", rank=264, mentions=2),
                 dict(name="Ben Roberts", school="Texas Tech", pos="LB", rank=152, mentions=3),
                 dict(name="Brauntae Johnson", school="Notre Dame", pos="S", rank=45, mentions=5)]
        merged = combine(pfn, board)
        self.assertEqual([(p.get("rank"), p.get("mockRank")) for p in merged],
                         [(152, 1), (45, 2), (None, 3), (264, None)])
        with self.assertRaises(ValueError):
            combine(pfn, board + board)

    def test_avatar_and_wrong_class(self):
        from scripts.refresh_war_room_mocks import nutshell
        self.rows[1][0] = "C\nCorner"
        self.assertIn("Corner", [p["name"] for p in consensus(4, self.rows)])
        with self.assertRaises(ValueError):
            nutshell("<title>2028 NFL Draft Consensus Big Board</title>")
