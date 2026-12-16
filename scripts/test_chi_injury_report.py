import unittest
from chi_injury_report import validate_sparse_report

class EarlyReport(unittest.TestCase):
    teams = {'Bears': 'CHI', 'Bills': 'BUF'}
    rows = {('CHI', 'player'): [['Player', 'DE', '', 'Limited', '']]}
    report = (
        '<div class="d3-o-section-sub-title"><span>Bears</span></div></div>'
        '<div class="d3-o-table--horizontal-scroll"><table><thead><tr>'
        '<th>Player</th><th>Position</th><th>Injuries</th><th>Practice Status</th>'
        '<th>Game Status</th></tr></thead><tbody><tr><td>Player</td><td>DE</td>'
        '<td></td><td>Limited</td><td></td></tr></tbody></table></div>'
        '<div class="d3-o-section-sub-title"><span>Bills</span></div></div>'
        '<section class="d3-l-grid--outer d3-l-section-row nfl-o-no-results">'
        '<p>No Injuries Reported</p></section>'
    )

    def test_early(self):
        validate_sparse_report(self.report, self.teams, self.rows)

    def test_incomplete(self):
        for source in (self.report.split('Bills')[0], self.report + self.report,
                       self.report.replace('No Injuries Reported', 'Loading'),
                       self.report.replace('Game Status', 'Other'),
                       self.report.replace('</tbody>', '<tr></tr></tbody>')):
            with self.subTest(source=source), self.assertRaises(ValueError):
                validate_sparse_report(source, self.teams, self.rows)
        with self.assertRaises(ValueError):
            validate_sparse_report(self.report, self.teams, {})
