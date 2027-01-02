import unittest
from scripts.bonus_outlook_archive import playoff_assets

class Paths(unittest.TestCase):
    def test_round_trip(self):
        source = """<iframe src="bracket-week-15.html?v=abc"></iframe><a href="../model.html">Rules</a><option value="ADL_2026_W17_full_dataframe.html"></option><a href="week-15.csv">CSV</a>fetch('index.html')<script src="../assets/gm-menu.js"></script>"""
        page = playoff_assets(source, archive=True)
        self.assertEqual(page.count('../../../playoff-picture/'),4)
        self.assertIn('../../../model.html',page)
        self.assertEqual(page,playoff_assets(page,archive=True))
        self.assertEqual(source,playoff_assets(page,archive=False))
