import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import verify_ext_pages as pages

class Pages(unittest.TestCase):
    def test_routine_routes(self):
        for name in ('refresh_rosters','refresh_extension_calculator'):
            workflow = (ROOT/'.github/workflows'/(name+'.yml')).read_text()
            self.assertNotIn('deploy_dashboard.yml',workflow)
            self.assertLess(workflow.index('git add docs/team-tools/board.json'),workflow.index('scripts/verify_ext_pages.py'))

    @patch.object(pages.time,'sleep')
    @patch.object(pages.subprocess,'run')
    @patch.object(pages,'matches')
    def test_current_stale_and_failed(self,check,run,sleep):
        data=b'{"quotes":[1],"teams":[1],"season":2026}'
        check.side_effect=[True,False,False,True]+[False]*15
        pages.verify(data,True)
        run.assert_not_called()
        pages.verify(data,True)
        run.assert_called_once()
        with self.assertRaises(RuntimeError):
            pages.verify(data)
        run.assert_called_once()
        with self.assertRaises(ValueError):
            pages.verify(b'{}',True)

    def test_no_hosted_runtime(self):
        for name in ('war-room/tracker.js','ext/index.html','comp/index.html','cap/index.html'):
            self.assertNotRegex((ROOT/'docs'/name).read_text(),r'posit[.]cloud|shinyapps[.]io')
        for p in (ROOT/'.github/workflows').glob('*.yml'):
            self.assertNotRegex(p.read_text(),r'(?i)deploy_shinyapps[.]R|rsconnect|POSIT_(?:ACCOUNT|CLIENT|EXT)|SHINYAPPS_|ADL_DEPLOY_TARGET')
        for name in ('deploy_shinyapps.R', 'dashboard_targets.R'):
            source = (ROOT/'scripts'/name).read_text()
            self.assertIn('Hosted publishing retired',source)
            self.assertNotRegex(source, r'(?i)rsconnect|deployApp|Sys.getenv')
        for folder in ('team-tools','ext','cap','comp','war-room'):
            for path in (ROOT/'docs'/folder).rglob('*'):
                if path.suffix in ('.js','.css','.html','.json'):
                    self.assertNotRegex(path.read_text(), r'(?i)posit[.]cloud|shinyapps[.]io',str(path))

    def test_manager_assets(self):
        import json
        folder = ROOT / 'docs/team-tools'
        board = json.loads((folder/'board.json').read_text())
        for css in ('cap-manager.css','comp-tracker.css','gm-conference.css'):
            self.assertEqual((ROOT/'www'/css).read_bytes(),(folder/css).read_bytes())
        for team in board['teams']:
            view=json.loads((folder/'views'/(team['id']+'.json')).read_text())
            self.assertEqual((view['code'],view['rosterDate'],view['built']),
                             (team['id'],board['rosterDate'],board['comp']['built_at']))
            for key,token in [('summary','cap-equation'),('comp','comp-pick-board'),('roster','cap-roster-table')]:
                self.assertIn(token,view[key])

class LatePages(unittest.TestCase):
    def test_roster_build_finishes_after_six_minutes(self):
        board=b'{"quotes":[1],"teams":[1],"season":2026}'
        elapsed = 0
        def advance(seconds):
            nonlocal elapsed
            elapsed += seconds
        def ready(expected,url):
            return elapsed >= (341 if expected == board else 351)
        with patch.object(pages.time,'sleep',advance), patch.object(pages.subprocess,'run') as build, patch.object(pages,'matches',side_effect=ready) as read:
            pages.verify(board, True, b'war')
            build.assert_called_once()
            self.assertLessEqual(read.call_count,24)
            self.assertLess(elapsed,400)
