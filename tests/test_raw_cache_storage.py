"""Run offline with the league contract environment's PyYAML."""
import unittest
from pathlib import Path
import yaml

class CacheWrites(unittest.TestCase):
    def test_refresh_only_changed_data(self):
        files = Path(__file__).resolve().parents[1]/'.github/workflows'
        for name in ('refresh_rosters','refresh_extension_calculator','deploy_dashboard','rebuild_playoff_model'):
            with self.subTest(name=name):
                jobs=yaml.safe_load((files/(name+'.yml')).read_text())['jobs']
                steps=next(j['steps'] for j in jobs.values() if any(
                    'gm-raw-league-data-' in s.get('with',{}).get('key','') for s in j.get('steps',[])))
                restore=next(s for s in steps if s.get('id')=='raw_restore')
                self.assertEqual(restore['uses'],'actions/cache/restore@v5')
                self.assertIn('github.run_attempt',restore['with']['key'])
                self.assertIn('CURRENT_SEASON',restore['with']['restore-keys'])
                before=steps[steps.index(restore)+1]
                self.assertEqual(before['id'],'raw_before')
                save=steps[-1]
                self.assertEqual(save['uses'],'actions/cache/save@v5')
                self.assertTrue(save['continue-on-error'])
                self.assertEqual(save['with']['path'],restore['with']['path'])
                self.assertEqual(save['with']['key'],'${{ steps.raw_restore.outputs.cache-primary-key }}')
                digest="hashFiles('cache/raw_league_data/**')"
                self.assertIn(digest,before['run'])
                self.assertIn("success() && steps.raw_before.outcome == 'success'",save['if'])
                self.assertIn(digest+" != ''",save['if'])
                self.assertIn(digest+" != steps.raw_before.outputs.digest",save['if'])
                if name=='refresh_extension_calculator':
                    self.assertIn('should_run',restore['if'])
