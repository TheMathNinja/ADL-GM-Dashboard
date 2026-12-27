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

    def test_tracker_and_eligibility(self):
        from scripts.war_room_profiles import declarations, eligible
        def row(name, school, tag):
            return (f'<tr data-tracker-row="1"><td><a>{name}</a></td><td>LB</td><td>{school}</td>'
                    f'<td><span data-status="{tag}"></span></td></tr>')
        header = '<title>2027 NFL Draft Declarations Tracker</title>'
        sample = row("Ben Roberts", "Texas Tech", "transfer") + row("Ben Roberts", "Michigan State", "declared")
        sample += row("A&#x27;B", "OSU", "returning") + row("Player", "Texas", "opt_out")
        sample += ''.join(row('Test ' + chr(i), "School", "declared") for i in range(65, 91))
        tracker = declarations(header + sample + sample, 2027)
        rows = [dict(name=n, school=s) for n,s in [
            ("Ben Roberts", "Texas Tech"), ("Ben Roberts", "Michigan State"),
            ("A'B", "OSU"), ("Player", "Texas"), ("Unknown", "Iowa")]]
        self.assertEqual(eligible(rows, tracker), ([rows[1], rows[3], rows[4]], 2))
        for bad in (header, header.replace('2027', '2026') + sample):
            with self.assertRaises(ValueError):
                declarations(bad, 2027)

    def test_age_and_espn_identity(self):
        from datetime import date
        from scripts.war_room_profiles import ages, add_roster
        p = {"name": "Test Name", "school": "Texas"}
        source = {"season": {"year": 2026}, "team": {"id": "2"}, "athletes": [{"items": [
            {"fullName": "Test Name", "id": "76", "height": 74, "weight": 211}]}]}
        add_roster([p], source, 2026, 2)
        self.assertEqual((p["espn"], p["height"], p["weight"]), ("76", 74, 211))
        text = "| espn = 76\n| birth_date = {{Birth date and age|2005|6|1}}"
        entry = {"title": "Test Name", "revisions": [{"*": text}]}
        ages({"75": p}, [entry], date(2026, 5, 31))
        self.assertNotIn('age', p)
        ages({"76": p}, [entry], date(2026, 5, 31))
        self.assertEqual(p['age'], 20)
        ages({"76": p}, [entry], date(2026, 6, 1))
        self.assertEqual(p['age'], 21)
        self.assertNotIn('birth_date', p)

    def test_age_votes_and_conflicts(self):
        from datetime import date
        from scripts.war_room_ages import resolve
        today = date(2026, 5, 10)
        a, b, c = date(2004, 4, 1), date(2004, 5, 11), date(2004, 4, 2)
        p = {"espn": "7"}
        resolve(p, {"dlf": a, "wiki": b, "buzz": b}, today)
        self.assertEqual((p["age"], p["ageSource"], p["ageFlag"]), (21, "buzz", "age"))
        p["ageLinked"] = "buzz"
        resolve(p, {}, today)
        self.assertEqual((p["age"], p["ageSource"]), (22, "dlf"))
        resolve(p, {"school": b, "buzz": a, "wiki": a, "dlf": a}, today)
        self.assertEqual((p["age"], p["ageSource"], p["ageFlag"]), (21, "school", "age"))
        resolve(p, {"school": b, "buzz": a, "wiki": a, "dlf": a}, date(2026, 5, 11))
        self.assertEqual((p["age"], p["ageFlag"]), (22, "date"))
        resolve(p, {"school": a, "buzz": a, "wiki": a, "dlf": c}, today)
        self.assertEqual(p["ageFlag"], "date")
        resolve(p, dict.fromkeys(p["ageSources"], a), today)
        self.assertNotIn("ageFlag", p)
        resolve(p, {"school": today}, today)
        self.assertEqual(p["age"], 22)
        reviewed = {"espn": "4899484", "ageLinked": "buzz"}
        resolve(reviewed, {"dlf": a, "buzz": b, "wiki": b}, today)
        self.assertEqual(reviewed["ageSource"], "buzz")

    def test_age_source_parsing(self):
        from datetime import date
        from scripts.war_room_ages import dlf_table, profile_date
        record = {"name": "Test Player", "college": "Texas"}
        school = "<title>Test Player</title>Birthday is June 1, 2004"
        buzz = ('<script type="application/ld+json">{"@type":"Person","name":"Test Player",'
                '"affiliation":{"name":"Texas"},"birthDate":"2004-06-01"}</script>')
        for kind, html in [("school", school), ("buzz", buzz)]:
            self.assertEqual(profile_date(kind, html, record), date(2004, 6, 1))
            with self.assertRaises(ValueError):
                profile_date(kind, html.replace("Test Player", "Someone Else"), record)
        row = '<tr class="devy-table-body">' + ''.join(
            f"<td>{v}</td>" for v in ("", "2027", "Player, Test", "Texas", "2004-06-01", "WR")) + "</tr>"
        self.assertEqual(dlf_table(row, 2027), {("texas", "testplayer"): date(2004, 6, 1)})
        with self.assertRaises(ValueError):
            dlf_table(row, 2028)

    def test_weekly_age_checkpoint_during_outage(self):
        from datetime import date
        from scripts.war_room_ages import apply_checkpoints, resolve
        groups = [{"sources": ["wiki", "buzz"], "week": "2027-W12", "turns": 22}]
        monday, tuesday = date(2027, 3, 22), date(2027, 3, 23)
        p = {"espn": "5"}
        apply_checkpoints(p, {}, monday, groups)
        resolve(p, {}, monday)
        self.assertEqual(p["age"], 21)
        apply_checkpoints(p, {}, tuesday, groups)
        resolve(p, {}, tuesday)
        self.assertEqual(p["age"], 22)
        q = {"espn": "6"}
        fresh = {"wiki": date(2005, 3, 22)}
        apply_checkpoints(q, fresh, monday, groups)
        resolve(q, fresh, monday)
        self.assertEqual(q["ageSources"], {"wiki": 22, "buzz": 22})
        direct = {"buzz": date(2006, 3, 22)}
        apply_checkpoints(q, direct, tuesday, groups)
        resolve(q, direct, tuesday)
        self.assertEqual(q["ageFlag"], "age")
        self.assertEqual(q["ageSources"]["buzz"], 21)

    def test_decimal_age_and_fallback(self):
        from datetime import date
        from scripts.war_room_ages import age_tenths, apply_checkpoints, resolve
        born = date(2004, 1, 1)
        self.assertEqual(age_tenths(born, date(2026, 1, 1)), 220)
        self.assertEqual(age_tenths(born, date(2026, 1, 19)), 220)
        self.assertEqual(age_tenths(born, date(2026, 1, 20)), 221)
        self.assertEqual(age_tenths(born, date(2026, 12, 31)), 230)
        self.assertEqual(age_tenths(date(2004, 2, 29), date(2025, 3, 1)), 210)
        groups = [dict(week="2027-W01", turns=23, sources=["dlf", "wiki"],
                       startTenths=230, changeWeeks=[5])]
        p = {"espn": "6"}
        today = date(2027, 1, 26)
        apply_checkpoints(p, {}, today, groups)
        resolve(p, {}, today)
        self.assertEqual(p["ageTenths"], {"dlf": 231, "wiki": 231})
        resolve(p, {"wiki": born, "dlf": born}, today)
        self.assertEqual(p["ageTenths"], {"dlf": 231, "wiki": 231})
        self.assertEqual(p["age"], 23)
