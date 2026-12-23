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

    def test_all_explicitly_empty(self):
        empty=self.report[self.report.index('<section'):]
        page=''.join(f'<div class="d3-o-section-sub-title"><span>{name}</span></div></div>'+empty for name in self.teams)
        validate_sparse_report(page,self.teams,{})

    def test_incomplete(self):
        for source in (self.report.split('Bills')[0], self.report + self.report,
                       self.report.replace('No Injuries Reported', 'Loading'),
                       self.report.replace('Game Status', 'Other'),
                       self.report.replace('</tbody>', '<tr></tr></tbody>')):
            with self.subTest(source=source), self.assertRaises(ValueError):
                validate_sparse_report(source, self.teams, self.rows)
        with self.assertRaises(ValueError):
            validate_sparse_report(self.report, self.teams, {})


class WeekBoundary(unittest.TestCase):
    def test_redirect_does_not_supply_practice_evidence(self):
        from chi_injury_report import practice_source
        url='https://www.nfl.com/injuries/league/2026/reg'
        page='<title>Official NFL Injury Report for Players - Week 15 of the 2026 Season | NFL.com</title>Injuries - WEEK 15'
        self.assertIsNone(practice_source(page,url+'15',2026,16))
        self.assertEqual(practice_source(page,url+'15',2026,15),page)
        for wrong in (url+'16',url+'14','https://example.com/reg15'):
            with self.assertRaises(ValueError):
                practice_source(page,wrong,2026,16)
        with self.assertRaises(ValueError):
            practice_source('Injuries - WEEK 15',url+'15',2026,16)

    def test_readback(self):
        from chi_injury_report import verify_shared
        now='2026-12-23T03:00:00Z'
        row=dict(id='1',injury='Out')
        targets=dict(season=2026,week=16,sourceUpdatedAt=now,players=[row])
        shared=dict(targets,players={'1':row},generatedAt=now)
        verify_shared(targets,shared,dict(shared=shared),now)
        for update in (dict(week=15),dict(sourceUpdatedAt='2026-12-22T20:00:00Z'),
                       dict(players={}),dict(players={'1':dict(row,injury='Questionable')})):
            bad=dict(shared,**update)
            with self.assertRaises(RuntimeError):
                verify_shared(targets,bad,dict(shared=bad),now)
        with self.assertRaises(RuntimeError):
            verify_shared(targets,shared,{},now)
