import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import score_corrections as m
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_bonus_receipt import bonus_receipt


class CorrectionsTest(unittest.TestCase):
    def setUp(self):
        self.feed = {'week': '3', 'playerScore': [
            {'id': '001', 'score': '10.50', 'isAvailable': '1'},
            {'id': '002', 'score': '0'}]}
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(m, 'BASELINE', Path(self.tmp.name) / 'baseline.json'))
        self.enterContext(patch.object(m, 'OFFICIAL', Path(self.tmp.name) / 'official.json'))
        self.enterContext(patch.object(m, 'BONUS_RECEIPT', Path(self.tmp.name) / 'bonus.json'))
        self.enterContext(patch.object(m, 'CAPTURE', Path(self.tmp.name) / 'capture.json'))
        self.enterContext(patch.object(m, 'OBSERVATION', Path(self.tmp.name) / 'observation.json'))
        self.enterContext(patch.dict(os.environ, {
            'CURRENT_SEASON': '2026', 'LEAGUE_ID': '60206',
            'GITHUB_REPOSITORY': 'owner/repo', 'WORKER_WORKFLOW': 'refresh.yml',
            'GH_TOKEN': 'test-only'}))

    def snap(self, feed=None):
        return m.snapshot(feed or self.feed, 2026, '60206', 3)

    def baseline(self):
        m.BASELINE.write_text(json.dumps(dict(season=2026, league_id='60206', weeks={'3': self.snap()})))

    def run_poll(self, runs=(), ready=True, dry=False, seed=True):
        if seed:m.OBSERVATION.write_text(json.dumps({**self.snap(),'observed_at':(datetime.now(timezone.utc)-timedelta(minutes=6)).isoformat()}))
        args = ['check', '--week', '3'] + (['--dry-run'] if dry else [])
        def validate_with_production_signature(standings, results, players, week, now):
            return ready, 'test'
        with patch.object(sys, 'argv', args), patch.object(m, 'mfl', return_value=self.feed), \
                patch.object(m, 'validate', side_effect=validate_with_production_signature), \
                patch.object(m, 'request', return_value={'workflow_runs': list(runs)}) as api:
            m.main()
            return api.call_args_list

    def test_verified_report_uses_preliminary_even_on_retries(self):
        initial = self.snap()
        receipt = dict(initial, process='preliminary', status='success',
                       player_score_digest=initial['digest'])
        path = m.OFFICIAL.with_name('preliminary.json')
        path.write_text(json.dumps(receipt))
        self.assertEqual(m.changed_players(initial, initial), [])
        final = m.snapshot({'week': '3', 'playerScore': [
            {'id': '001', 'score': '11'}, {'id': '003', 'score': '0'}]}, 2026, '60206', 3)
        saved = m.verified_changes(initial, final)
        report = saved['correction_report']
        self.assertEqual((report['total'], report['revised'], report['added'], report['removed']),
                         (3, 1, ['003'], ['002']))
        retry = {**final, **saved}
        self.assertEqual(m.verified_changes(retry, final), saved)
        self.assertEqual(m.verified_changes(retry, initial)['correction_report']['total'], 0)
        for key, value in [('week', 4), ('league_id', '22686'), ('player_score_digest', 'bad')]:
            path.write_text(json.dumps({**receipt, key: value}))
            self.assertIsNone(m.verified_changes(initial, final)['correction_report']['changed_players'])

    def test_et_window_and_dst(self):
        for time, week in [
            ('2026-10-01T07:59:00+00:00', None), ('2026-10-01T08:00:00+00:00', 3),
            ('2026-10-02T03:59:00+00:00', 3), ('2026-10-02T04:00:00+00:00', None),
            ('2026-11-12T08:59:00+00:00', None), ('2026-11-12T09:00:00+00:00', 9),
            ('2026-09-10T08:45:00+00:00', None), ('2027-01-07T09:00:00+00:00', 17),
            ('2027-01-14T08:45:00+00:00', None), ('2026-09-29T08:45:00+00:00', None)]:
            self.assertEqual(m.target_week(datetime.fromisoformat(time), 2026), week, time)

    def test_order_metadata_and_format_do_not_trigger(self):
        before = self.snap()
        self.feed['playerScore'].reverse()
        self.feed['playerScore'][1].update(score='10.500', isAvailable='0')
        self.assertEqual(before, self.snap())

    def test_any_player_change_detected(self):
        before = self.snap()
        self.feed['playerScore'][1]['score'] = '-0.1'
        self.assertEqual(m.changed_players(before, self.snap()), ['002'])

    def test_added_and_removed_players(self):
        before = self.snap()
        self.feed['playerScore'][1]['id'] = '003'
        self.assertEqual(m.changed_players(before, self.snap()), ['002', '003'])

    def test_invalid_feeds(self):
        for edit in [dict(week='2'), dict(playerScore=[]),
                     dict(playerScore=[{'id': '1', 'score': 'NaN'}]),
                     dict(playerScore=[{'id': '1', 'score': '2'}] * 2)]:
            with self.assertRaises(ValueError):
                self.snap({**self.feed, **edit})

    def test_no_change_skips_worker(self):
        self.baseline()
        receipt=dict(season=2026,league_id='60206',week=3,process='corrections',status='success',payouts_verified=True,bonus_mfl_verified=True,run_id='123',completed_at='2026-10-01T08:30:00Z')
        m.OFFICIAL.write_text(json.dumps(receipt))
        m.BONUS_RECEIPT.write_text(json.dumps(bonus_receipt()))
        self.assertEqual(self.run_poll(), [])
        m.OFFICIAL.write_text(json.dumps({**receipt,'payouts_verified':False}))
        self.assertFalse(m.official_complete(2026,'60206',3))

    def test_boolean_alone_cannot_skip_official_refresh(self):
        self.baseline()
        m.OFFICIAL.write_text(json.dumps(dict(season=2026,league_id='60206',week=3,status='success',bonus_mfl_verified=True,run_id='123')))
        self.assertEqual(len(self.run_poll()), 2)
        for change in [dict(status='queued'), dict(run_id='old'), dict(results=[])]:
            m.BONUS_RECEIPT.write_text(json.dumps({**bonus_receipt(),**change}))
            self.assertEqual(len(self.run_poll()), 2)

    def test_missing_baseline_refreshes_not_silently_adopts(self):
        calls = self.run_poll()
        self.assertEqual(len(calls), 2)
        self.assertFalse(m.BASELINE.exists())
        self.assertEqual(calls[1].args[1]['inputs']['score_status'], 'official')

    def test_changed_score_dispatches_same_week(self):
        self.baseline()
        self.feed['playerScore'][1]['score'] = '1'
        calls = self.run_poll()
        self.assertEqual(calls[1].args[1]['inputs']['ready_week'], '3')
        self.assertEqual(calls[1].args[1]['inputs']['score_revision'], self.snap()['digest'])

    def test_in_progress_suppresses_and_failed_retries(self):
        self.assertEqual(len(self.run_poll([dict(status='in_progress')])), 1)
        self.assertEqual(len(self.run_poll([dict(status='completed', conclusion='failure')]*100)), 2)

    def test_same_revision_failure_has_six_hour_backoff(self):
        self.assertEqual([m.retry_delay(n).total_seconds() for n in (1,2,3,10)],[600,3600,21600,21600])
        digest = self.snap()['digest']
        now = datetime.now(timezone.utc)
        recent = dict(status='completed', conclusion='failure', display_title='correction ' + digest,
                      updated_at=now.isoformat())
        self.assertEqual(len(self.run_poll([recent])), 1)
        old = dict(recent, updated_at='2026-01-01T00:00:00Z')
        self.assertEqual(len(self.run_poll([old])), 2)

    def test_repair_releases_backoff_but_documentation_edit_does_not(self):
        now=datetime.now(timezone.utc)
        failed=dict(status='completed',conclusion='failure',display_title='correction abc',head_sha='old',updated_at=now.isoformat())
        with patch.dict(os.environ,{'GITHUB_SHA':'new','GITHUB_REPOSITORY':'owner/repo'}):
            for path,deferred in [('docs/index.html',True),('scripts/refresh.py',False)]:
                with patch.object(m,'request',return_value={'files':[{'filename':path}]}):
                    self.assertEqual(bool(m.recent_failed_revision([failed],'abc',now)),deferred)

    def test_successful_old_revision_does_not_block_new_change(self):
        self.assertEqual(len(self.run_poll([dict(status='completed', conclusion='success')])), 2)

    def test_dry_run_and_unreconciled_feeds_do_not_dispatch(self):
        self.assertEqual(self.run_poll(dry=True), [])
        self.assertEqual(self.run_poll(ready=False), [])

    def test_completion_acknowledges_processed_snapshot(self):
        with patch.object(m, 'mfl', return_value=self.feed):
            m.capture(2026, '60206', 3)
            m.complete(2026, '60206', 3)
        saved=m.load_baseline(2026, '60206')['weeks']['3']
        self.assertEqual(saved['digest'],self.snap()['digest'])
        self.assertTrue(saved['captured_at']);self.assertTrue(saved['verified_at'])
        self.assertEqual(len(self.run_poll()), 2)  # Scores alone do not acknowledge MFL entry.

    def test_unchanged_week_requires_initial_official_refresh(self):
        self.baseline()
        self.assertEqual(len(self.run_poll()), 2)

    def test_midrun_change_not_acknowledged(self):
        with patch.object(m, 'mfl', return_value=self.feed):
            m.capture(2026, '60206', 3)
            self.feed['playerScore'][0]['score'] = '11'
            with self.assertRaises(ValueError):
                m.complete(2026, '60206', 3)
        self.assertFalse(m.BASELINE.exists())

    def test_other_league_or_season_baseline_ignored(self):
        self.baseline()
        self.assertEqual(m.load_baseline(2025, '60206')['weeks'], {})
        self.assertEqual(m.load_baseline(2026, '22686')['weeks'], {})

    def test_reversion_is_a_change(self):
        original = self.snap()
        self.feed['playerScore'][1]['score'] = '1'
        corrected = self.snap()
        self.assertEqual(m.changed_players(corrected, original), ['002'])

    def test_stability_window_changes_reset_and_stale_observations_expire(self):
        now=datetime.fromisoformat('2026-10-01T08:00:00+00:00')
        current=self.snap()
        self.assertFalse(m.settled_observation(current,now))
        self.assertFalse(m.settled_observation(current,now+timedelta(minutes=4)))
        self.assertTrue(m.settled_observation(current,now+timedelta(minutes=5)))
        self.feed['playerScore'][0]['score']='12'
        self.assertFalse(m.settled_observation(self.snap(),now+timedelta(minutes=6)))
        self.assertFalse(m.settled_observation(self.snap(),now+timedelta(hours=2)))

    def test_pre_update_observation_does_not_establish_stability(self):
        now=datetime.fromisoformat('2026-10-01T08:00:00+00:00')
        m.OBSERVATION.write_text(json.dumps({**self.snap(),'observed_at':(now-timedelta(minutes=10)).isoformat()}))
        self.assertFalse(m.settled_observation(self.snap(),now))

    def test_first_observation_waits_without_dispatch_or_failure(self):
        self.assertEqual(self.run_poll(seed=False),[])

    def test_github_backup_slots_thirty_minutes_apart_can_establish_stability(self):
        now=datetime.fromisoformat('2026-10-01T10:30:00+00:00')
        self.assertFalse(m.settled_observation(self.snap(),now))
        self.assertTrue(m.settled_observation(self.snap(),now+timedelta(minutes=30)))

    def test_malformed_or_naive_cached_observations_restart_wait_safely(self):
        now=datetime.fromisoformat('2026-10-01T08:00:00+00:00')
        for value in ([],{**self.snap(),'observed_at':'2026-10-01T08:00:00'}):
            m.OBSERVATION.write_text(json.dumps(value))
            self.assertFalse(m.settled_observation(self.snap(),now))

    def test_premature_manual_official_capture_is_rejected_before_fetch(self):
        with patch.dict(os.environ,{'REFRESH_PROCESS':'corrections'}),patch.object(m,'datetime',wraps=datetime)as clock,patch.object(m,'mfl')as fetch:
            clock.now.return_value=datetime.fromisoformat('2026-10-01T07:51:00+00:00')
            with self.assertRaisesRegex(ValueError,'04:00'):m.capture(2026,'60206',3)
            fetch.assert_not_called()

    def test_pre_update_completion_receipt_does_not_count_as_corrected_publication(self):
        m.OFFICIAL.write_text(json.dumps(dict(season=2026,league_id='60206',week=3,status='success',bonus_mfl_verified=True,run_id='123',completed_at='2026-10-01T07:59:00Z')))
        m.BONUS_RECEIPT.write_text(json.dumps(bonus_receipt()))
        self.assertFalse(m.official_complete(2026,'60206',3))


if __name__ == '__main__':
    unittest.main()
