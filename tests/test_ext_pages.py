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
            self.assertNotIn('deploy_shinyapps.R',p.read_text())
