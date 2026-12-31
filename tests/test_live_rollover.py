import base64
import copy
import datetime as dt
import io
import json
import ssl
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import collect_live_bonus as c


class ScheduledBudget(unittest.TestCase):
    def test_watch_uses_existing_collector_only(self):
        from unittest.mock import Mock
        collector = Mock(league="ADL", season=2026, minimum_week=16)
        with patch.object(c.urllib.request, "urlopen") as hosted, patch.object(Path, "read_text") as files:
            result = c.scheduled_forecast(collector, Path("."))
            files.assert_not_called()
            hosted.assert_not_called()
        collector.collect.assert_called_once_with()
        self.assertIs(result, collector.collect.return_value)
        self.assertIs(result, collector.kickoff_snapshot)


class RolloverTests(unittest.TestCase):
    def test_directory_contention_rechecks_without_publishing(self):
        import mfl_budget as budget
        collector = c.Collector('ADL', 2026)
        def deferred():
            return budget._public_read({'kind':'players'}, 8)
        with patch.object(budget,'_control',return_value=1000) as read, patch.object(c.time,'sleep'), patch.object(budget,'_workload',return_value='essential'), patch.object(c.time,'monotonic',side_effect=[0]+[i for i in range(8) for _ in range(2)]):
            with self.assertRaisesRegex(budget.CoordinationError,'Public reference deferred') as failure:
                deferred()
            self.assertEqual(read.call_count,8)
        with patch.object(c,'scheduled_forecast',side_effect=[failure.exception,{'week':17}]) as forecast, patch.object(c.time,'sleep') as wait, patch.object(c,'publish') as publish:
            self.assertEqual(c.single_refresh(collector,Path('.')),{'week':17})
            wait.assert_called_once_with(60)
            self.assertEqual(forecast.call_count,2)
            publish.assert_not_called()

    def test_directory_deferral_is_bounded_and_invalid_data_fails_closed(self):
        from mfl_budget import CoordinationError
        for reason, calls in [('Public reference deferred',2),('Invalid public reference',1)]:
            with patch.object(c,'scheduled_forecast',side_effect=CoordinationError(reason)) as forecast, patch.object(c.time,'sleep') as wait:
                with self.assertRaises(CoordinationError):
                    c.single_refresh(c.Collector('FAFL',2026),Path('.'))
                self.assertEqual(forecast.call_count,calls)
                self.assertEqual(wait.call_count,calls-1)

    def test_reference_fallback_requires_complete_verified_directory(self):
        from mfl_budget import CoordinationError
        collector=c.Collector('ADL',2026)
        result={'0001':{'players':{'player':[{'id':'42'}]}}}
        directory={'42':{'id':'42','position':'WR'}}
        with patch.object(collector,'get',side_effect=CoordinationError('Public reference deferred')):
            self.assertEqual(collector.player_directory(result,([],{},directory)), directory)
            for cache in (None,([],{},{})):
                with self.assertRaises(CoordinationError):
                    collector.player_directory(result,cache)
        with patch.object(collector,'get',side_effect=CoordinationError('Invalid public reference')):
            with self.assertRaises(CoordinationError):
                collector.player_directory(result,([],{},directory))

    def test_withheld_permit_rechecks_once(self):
        from mfl_budget import CoordinationError
        collector = c.Collector('ADL', 2026)
        for reason in ('MFL coordinator unavailable; request withheld', 'MFL permit deadline exceeded; request withheld'):
            with patch.object(c,'scheduled_forecast',side_effect=[CoordinationError(reason),{'week':16}]), patch.object(c.time,'sleep') as wait:
                self.assertEqual(c.single_refresh(collector,Path('.')),{'week':16})
                wait.assert_called_once_with(60)
        with patch.object(c,'scheduled_forecast',side_effect=CoordinationError('MFL Actions secret missing; request withheld')), patch.object(c.time,'sleep') as wait:
            with self.assertRaises(CoordinationError):
                c.single_refresh(collector,Path('.'))
            wait.assert_not_called()

    def setUp(self):
        from unittest.mock import patch
        from mfl_budget import Budget
        now = [0.]
        def advance(seconds):
            now[0] += seconds
        budget = Budget(clock=lambda: now[0], sleep=advance)
        self.addCleanup(budget.db.close)
        guard = patch('collect_live_bonus.guarded_open', budget.open)
        guard.start()
        self.addCleanup(guard.stop)


    def test_scheduled_mfl_timeout_retries_before_publish_only_once(self):
        collector=c.Collector('ADL',2026)
        error=c.MFLReadExhausted('liveScoring')
        error.__cause__=TimeoutError()
        with patch.object(c,'scheduled_forecast',side_effect=[error,{'week':15}]) as fetch, patch.object(c.time,'sleep') as wait:
            self.assertEqual(c.single_refresh(collector,Path('.')),{'week':15})
            self.assertEqual(fetch.call_count,2)
            wait.assert_called_once_with(60)
        with patch.object(c,'scheduled_forecast',side_effect=error) as fetch, patch.object(c.time,'sleep'):
            with self.assertRaises(c.MFLReadExhausted):
                c.single_refresh(collector,Path('.'))
            self.assertEqual(fetch.call_count,2)

    def test_no_retry_on_rate_limit_or_denial(self):
        for code in (403,429):
            error=c.MFLReadExhausted('liveScoring')
            error.__cause__=c.urllib.error.HTTPError('url',code,'error',{},None)
            with patch.object(c,'scheduled_forecast',side_effect=error) as fetch, patch.object(c.time,'sleep') as wait:
                with self.assertRaises(c.MFLReadExhausted):
                    c.single_refresh(c.Collector('FAFL',2026),Path('.'))
                self.assertEqual(fetch.call_count,1)
                wait.assert_not_called()

    def test_backup_requires_complete_forecast_not_new_scores_only(self):
        now=dt.datetime.now(dt.timezone.utc)
        snapshot=dict(league='ADL',season=2026,week=15,fetchedAt=now.isoformat(),forecastsPending=True)
        self.assertFalse(c.fresh_forecast(snapshot,'ADL',2026,15,now))
        with patch.object(c,'usable_forecast',return_value=True):
            snapshot['forecastsPending']=False
            self.assertTrue(c.fresh_forecast(snapshot,'ADL',2026,15,now))
            self.assertFalse(c.fresh_forecast(snapshot,'FAFL',2026,15,now))
            self.assertFalse(c.fresh_forecast(snapshot,'ADL',2026,15,now+dt.timedelta(minutes=55)))
            self.assertFalse(c.fresh_forecast(snapshot,'ADL',2026,15,now-dt.timedelta(minutes=1)))
    def test_watch_uses_monday_eastern_scoreboard_after_utc_midnight(self):
        import nfl_live_calendar as calendar
        now = dt.datetime(2026, 12, 8, 1, 32, tzinfo=dt.timezone.utc)
        event = dict(id='dal-sea', date='2026-12-08T01:15Z',
                     status=dict(type=dict(state='in', completed=False)))
        with patch.dict(calendar._recently_live, clear=True), \
                patch.object(calendar, 'games', return_value=[event]) as games:
            self.assertTrue(calendar.active(now, 2026, lead_minutes=65))
            games.assert_called_once_with(2026, dt.date(2026, 12, 7))

    def test_watch_falls_back_if_daily_scoreboard_is_unavailable(self):
        import nfl_live_calendar as calendar
        now = dt.datetime(2026, 12, 8, 1, 32, tzinfo=dt.timezone.utc)
        with patch.object(calendar, 'games', side_effect=[TimeoutError(), []]) as games:
            self.assertFalse(calendar.active(now, 2026, lead_minutes=65))
            self.assertEqual(games.call_args.args, (2026,))

    def test_live_monday_restart_with_cached_season_missing_game(self):
        import nfl_live_calendar as calendar
        now = dt.datetime(2026, 12, 15, 1, 17, tzinfo=dt.timezone.utc)
        final = dict(id='other', date='2026-12-13T18:00Z',
                     status=dict(type=dict(state='post', completed=True)))
        live = dict(id='jac-pit', date='2026-12-15T01:15Z',
                    status=dict(type=dict(state='in', completed=False)))
        def feed(url, timeout):
            events = [live] if 'dates=20261214' in url else [final]
            return io.BytesIO(json.dumps(dict(events=events)).encode())
        with patch.dict(calendar._cached, clear=True), patch.dict(calendar._recently_live, clear=True), \
                patch.object(calendar.urllib.request, 'urlopen', side_effect=feed):
            self.assertEqual(calendar.games(2026), [final])
            self.assertTrue(c.near_window(now))
            self.assertTrue(c.window(now))

    def test_final_grace_tracks_all_live_games_and_allows_collection_retry(self):
        import nfl_live_calendar as calendar
        now = dt.datetime(2026, 12, 4, 4, 5, tzinfo=dt.timezone.utc)
        kickoff = (now - dt.timedelta(hours=3)).isoformat()
        def event(game_id, state, completed=False):
            return dict(id=game_id, date=kickoff,
                        status=dict(type=dict(state=state, completed=completed)))
        with patch.dict(calendar._recently_live, clear=True):
            self.assertTrue(calendar.coverage_due([event('one', 'in'), event('two', 'in')], now))
            finals = [event('two', 'post', True)]
            self.assertTrue(calendar.coverage_due(finals, now + dt.timedelta(minutes=8)))
            self.assertFalse(calendar.coverage_due(finals, now + dt.timedelta(minutes=13)))
            self.assertFalse(calendar.coverage_due([event('unseen', 'post', True)], now))

    def test_playoff_bye_does_not_count_as_a_franchise(self):
        teams = [{'id': fid, 'score': '0'} for fid in sorted(c.IDS)]
        node = {'matchup': [{'franchise': [team, {'id': 'BYE'}]} for team in teams]}
        self.assertEqual(set(c.franchises(node)), c.IDS)
        self.assertTrue(all(not opponents for opponents in c.weekly_opponents(node).values()))
        node['matchup'].pop()
        with self.assertRaisesRegex(ValueError, 'all 32'):
            c.franchises(node)

    def test_cold_mfl_read_recovers_before_publication_after_two_transient_failures(self):
        collector = c.Collector('ADL')
        timeout = c.urllib.error.URLError(TimeoutError('TLS handshake lost'))
        with patch.object(c.urllib.request, 'urlopen', side_effect=[
            timeout, io.BytesIO(b'{'), io.BytesIO(b'{"liveScoring":{"week":"12"}}')
        ]) as request, patch.object(c.time, 'sleep') as sleep:
            self.assertEqual(collector.get('liveScoring')['week'], '12')
        self.assertEqual([call.kwargs['timeout'] for call in request.call_args_list], [8, 12, 25])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])

    def test_adl_weekly_results_uses_league_host_for_final_transient_retry(self):
        collector = c.Collector('ADL')
        with patch.object(c.urllib.request, 'urlopen', side_effect=[
            TimeoutError(), TimeoutError(), io.BytesIO(b'{"weeklyResults":{"week":"12"}}')
        ]) as read, patch.object(c.time, 'sleep'):
            self.assertEqual(collector.get('weeklyResults', '&W=12', ttl=1200)['week'], '12')
        self.assertEqual(read.call_count, 3)
        self.assertIn('https://www46.myfantasyleague.com/', read.call_args.args[0].full_url)

    def test_exhausted_and_permanent_mfl_reads_do_not_cache_false_success(self):
        http = c.urllib.error.HTTPError
        for error, kind, attempts in (
            (TimeoutError('lost'), c.MFLReadExhausted, 3),
            (http('https://example.test', 403, 'Forbidden', {}, None), http, 1),
            (c.urllib.error.URLError(ssl.SSLCertVerificationError('invalid')), c.urllib.error.URLError, 1),
        ):
            with self.subTest(error=error):
                collector = c.Collector('FAFL')
                with patch.object(c.urllib.request, 'urlopen', side_effect=error) as request, patch.object(c.time, 'sleep'):
                    with self.assertRaises(kind):collector.get('weeklyResults', '&W=11', ttl=1200)
                self.assertEqual(request.call_count, attempts)
                self.assertEqual(collector.cache, {})

    def test_mfl_rate_limit_respects_retry_after_or_yields_to_later_watch(self):
        http = c.urllib.error.HTTPError
        short = http('https://example.test', 429, 'Rate limited', {'Retry-After':'6'}, None)
        long = http('https://example.test', 429, 'Rate limited', {'Retry-After':'90'}, None)
        with patch.object(c.urllib.request, 'urlopen', side_effect=[short, io.BytesIO(b'{"liveScoring":{}}')]), \
                patch.object(c.time, 'sleep') as sleep:
            c.Collector('ADL').get('liveScoring')
        sleep.assert_called_once_with(6)
        with patch.object(c.urllib.request, 'urlopen', side_effect=long) as request, patch.object(c.time, 'sleep') as sleep:
            with self.assertRaises(c.MFLReadExhausted):c.Collector('FAFL').get('liveScoring')
        sleep.assert_not_called()
        request.assert_called_once()

    def test_matchup_batch_survives_three_transient_player_score_timeouts(self):
        from build_weekly_matchups import MatchupCollector
        collector = MatchupCollector('FAFL')
        timeout = c.urllib.error.URLError(TimeoutError('read timed out'))
        with patch.object(c.urllib.request, 'urlopen', side_effect=[
            timeout, timeout, timeout, io.BytesIO(b'{"playerScores":{"week":"9"}}')
        ]) as request, patch.object(c.time, 'sleep') as sleep:
            self.assertEqual(collector.get('playerScores', '&W=9', ttl=300)['week'], '9')
            self.assertEqual(collector.get('playerScores', '&W=9', ttl=300)['week'], '9')
        self.assertEqual([call.kwargs['timeout'] for call in request.call_args_list], [12,20,25,25])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [3,3,3,4])

    def receipt(self, league='ADL'):
        return dict(season=2026, week=7, league_id={'ADL':'60206','FAFL':'22686'}[league],
                    status='success', process='corrections', bonus_mfl_verified=True,
                    payouts_verified=True, run_id='123')

    def test_only_verified_current_season_official_receipt_advances_week(self):
        for league in ('ADL', 'FAFL'):
            receipt = self.receipt(league)
            self.assertEqual(c.correction_next_week(receipt, league, 2026, 7, '123'), 8)
            for field, value in [('season',2025),('status','failure'),('process','preliminary'),
                                 ('bonus_mfl_verified',False),('payouts_verified',False),('league_id','other')]:
                invalid = dict(receipt, **{field:value})
                self.assertEqual(c.correction_next_week(invalid, league, 2026), 1)
                with self.assertRaises(ValueError): c.correction_next_week(invalid, league, 2026, 7, '123')
            with self.assertRaises(ValueError): c.correction_next_week(receipt, league, 2026, 7, 'old-run')
            self.assertEqual(c.correction_next_week(dict(receipt, week=12), league, 2026), 13)
            self.assertEqual(c.correction_next_week(dict(receipt, week=17), league, 2026), 18)

    def test_wrong_explicit_week_is_rejected_not_relabelled(self):
        collector = c.Collector('ADL', minimum_week=8)
        with patch.object(collector, 'get', return_value={'week':'7'}) as get:
            with self.assertRaisesRegex(ValueError, 'requested upcoming week'): collector.collect()
            self.assertEqual(get.call_args.args, ('liveScoring', '&DETAILS=1&W=8'))

    def test_preview_week_cannot_be_used_to_publish(self):
        with patch.object(sys, 'argv', ['watch', '--league', 'ADL', '--once', '--preview-week', '8']), \
                patch.object(c, 'publish') as publish, self.assertRaises(SystemExit):
            c.main()
        publish.assert_not_called()

    def test_pregame_rollover_uses_new_lineups_and_corrected_history(self):
        for league in ('ADL', 'FAFL'):
            collector = c.Collector(league, minimum_week=2)
            fs = [dict(id=f'{i:04}', score='0', players={'player':[
                dict(id='new', score='0', status='starter', gameSecondsRemaining='3600')]}) for i in range(1,33)]
            positions = 'QB RB WR WR WR WR TE PK PN DT DT DE DE LB LB LB CB CB S S S'.split()
            prior = [dict(id=str(i), position=pos, name='Prior', team='DEN')
                     for i, pos in enumerate(positions)]
            pool = [dict(id=p['id'], score='7') for p in prior]
            calls = []
            def get(kind, extra='', **kwargs):
                calls.append((kind, extra))
                if kind == 'liveScoring':
                    return dict(week='2', franchise=fs) if '&W=2' in extra else dict(week='1')
                if kind == 'weeklyResults':
                    return dict(week='1', franchise=[dict(id=f['id'], score='123.4', opt_pts='150', player=pool) for f in fs])
                return {
                    'league':dict(starters=dict(count='1',iop_starters='0',idp_starters='1',position=[dict(name='LB',limit='1')])),
                    'players':dict(player=prior+[dict(id='new',name='Upcoming starter',position='LB',team='DEN')]),
                    'rosters':dict(franchise=[dict(id=f['id'],player=[dict(id='new',status='ROSTER')]) for f in fs]),
                    'projectedScores':dict(week='2',playerScore=[dict(id='new',score='10')]),
                    'playerScores':dict(playerScore=[]),'injuries':dict(week='2',injury=[])}[kind]
            no_sim = types.SimpleNamespace(load_model=lambda league:{},add_probabilities=lambda snapshot,model:snapshot)
            with patch.object(collector,'get',side_effect=get), patch.object(collector,'scoring_details',return_value={}), \
                    patch.object(collector,'game_states',return_value={'DEN':dict(state='pre',kickoff=1)}), \
                    patch.object(c,'load_calibration',return_value={}), patch.dict(sys.modules,{'live_win_probability':no_sim}):
                result = collector.collect()
            self.assertEqual((result['week'],result['sourceWeek']), (2,2))
            self.assertEqual(result['completed'][0]['teams'][0]['score'],123.4)
            self.assertEqual(result['completed'][0]['teams'][0]['potential'], 147 if league == 'ADL' else 150)
            self.assertEqual(result['teams'][0]['score'],0)
            self.assertEqual(result['teams'][0]['starters'][0]['name'],'Upcoming starter')
            self.assertIn(('projectedScores','&W=2'),calls)
            self.assertIn(('injuries','&W=2'),calls)

    def test_no_backward_week_or_timestamp_or_postseason_regression(self):
        old=dict(league='ADL',season=2026,week=8,fetchedAt='2026-10-29T14:00:00Z')
        self.assertFalse(c.snapshot_advances(old,dict(old,week=7,fetchedAt='2026-10-29T15:00:00Z')))
        self.assertFalse(c.snapshot_advances(old,dict(old,fetchedAt='2026-10-29T13:00:00Z')))
        self.assertTrue(c.snapshot_advances(old,dict(old,week=9)))
        self.assertFalse(c.snapshot_advances(dict(old,complete=True),old))
        self.assertTrue(c.snapshot_advances(old,dict(old,season=2027,week=1)))

    def test_refresh_race_keeps_same_week_worker_but_yields_to_corrections(self):
        snapshot = dict(league='ADL', season=2026, week=14, fetchedAt='2026-12-14T01:26:00Z',
                        officialCorrectionWeek=13, officialCorrectionAt='2026-12-10T09:00:00Z')
        current = dict(snapshot, fetchedAt='2026-12-14T01:26:30Z')
        def api(path, token, method='GET', data=None):
            if '/git/ref/' in path:
                return {'object': {'sha': 'head'}}
            if '/git/blobs' in path:
                return {'sha': 'blob'}
            if '/contents/watch-state.json' in path:
                return {'content': base64.b64encode(json.dumps(current).encode()).decode()}
            self.fail('A stale worker must never advance the branch')
        with patch.object(c, 'github', side_effect=api):
            self.assertIsNone(c.publish('fixture', 'token', snapshot))
            current['officialCorrectionAt'] = '2026-12-14T01:25:00Z'
            self.assertIs(c.publish('fixture', 'token', snapshot), False)

    def test_incomplete_odds_never_replace_gameday(self):
        teams = [dict(id=f'{i:04}', projectedScore=10, opponentIds=[], liveMatchups={}) for i in range(1, 33)]
        snapshot = dict(week=14, liveProbabilityModel={'id': 'fixture'}, teams=teams)
        self.assertFalse(c.usable_forecast(snapshot))
        for team, other in zip(teams, reversed(teams)):
            team.update(opponentIds=[other['id']], liveMatchups={other['id']: dict(win=.5, loss=.5, tie=0)})
        self.assertTrue(c.usable_forecast(snapshot))
        teams[0]['liveMatchups'] = {}
        self.assertFalse(c.usable_forecast(snapshot))
        teams[0]['opponentIds'] = []
        self.assertTrue(c.usable_forecast(snapshot))
        self.assertFalse(c.usable_forecast(dict(snapshot, week=12)))
        self.assertFalse(c.usable_forecast(dict(snapshot, forecastsPending=True)))
        teams[1]['projectedScore'] = float('nan')
        self.assertFalse(c.usable_forecast(snapshot))

    def test_branch_guard_prevents_a_late_worker_overwriting_rollover(self):
        old=dict(league='ADL',season=2026,week=8,fetchedAt='2026-10-29T14:00:00Z')
        calls=[]
        def api(path,token,method='GET',data=None):
            calls.append(method)
            if '/git/ref/' in path:return {'object':{'sha':'head'}}
            if '/git/blobs' in path:return {'sha':'blob'}
            if '/contents/watch-state.json' in path:return {'content':base64.b64encode(json.dumps(old).encode()).decode()}
            raise AssertionError(path)
        with patch.object(c,'github',side_effect=api):
            c.publish('owner/repo','token',dict(old,week=7,fetchedAt='2026-10-29T15:00:00Z'))
        self.assertNotIn('PATCH',calls)

    def test_newer_correction_beats_a_later_scrape_from_old_worker(self):
        current=dict(league='ADL',season=2026,week=8,fetchedAt='2026-10-29T14:00:00Z',
                     officialCorrectionWeek=7,officialCorrectionAt='2026-10-29T13:00:00Z')
        stale=dict(current,fetchedAt='2026-10-29T15:00:00Z',officialCorrectionWeek=6)
        self.assertFalse(c.snapshot_advances(current,stale))
        stale=dict(current,fetchedAt='2026-10-29T15:00:00Z',officialCorrectionAt='2026-10-29T12:00:00Z')
        self.assertFalse(c.snapshot_advances(current,stale))
        self.assertTrue(c.snapshot_advances(current,dict(current,fetchedAt='2026-10-29T15:00:00Z')))

    def test_collector_uses_schedule_for_active_and_wakeup_checks(self):
        from unittest.mock import patch
        now = dt.datetime.fromisoformat('2026-11-26T01:00:00+00:00')
        with patch.object(c, 'calendar_active', return_value=True) as schedule:
            self.assertTrue(c.window(now))
            self.assertTrue(c.near_window(now))
            self.assertEqual(schedule.call_args.kwargs, {'lead_minutes': 65})



if __name__=='__main__': unittest.main()

class StarterCacheTests(unittest.TestCase):
    def setUp(self):
        self.watch = c.Collector('ADL', 2026)
        self.watch.use_history = True
        self.rules = dict(count='21', idp_starters='12', iop_starters='7',
                          position=[dict(name=p, limit=n) for p,n in zip(
                              'QB RB WR TE PK PN DT DE LB CB S'.split(),
                              '1 1-2 2-4 1-2 1 1 2-3 2-3 1-3 2-4 2-3'.split())])
        self.watch.cache['league',''] = (c.time.time()-4000, dict(starters=self.rules, private='omit'))
        self.marker = dict(league='ADL', season=2026, week=16, starterCache=self.watch.starter_cache())
        self.watch.cache.clear()

    def test_transient_only_and_no_timestamp_renewal(self):
        from mfl_budget import CoordinationError
        self.assertNotIn('omit', json.dumps(self.marker))
        for error in (CoordinationError('MFL permit deadline exceeded; request withheld'),
                      c.MFLReadExhausted('league')):
            error.__cause__ = TimeoutError()
            with patch.object(self.watch,'get',side_effect=error), patch.object(c.urllib.request,'urlopen',return_value=io.BytesIO(json.dumps(self.marker).encode())):
                self.assertEqual(self.watch.starter_rules(16), self.rules)
                self.assertEqual(self.watch.starter_cache(), self.marker['starterCache'])

    def test_reject_bad_evidence(self):
        for change in [dict(league='FAFL'),dict(season=2025),dict(week=15),dict(starterCache=None),
                       dict(starterCache=dict(self.marker['starterCache'], at=c.time.time()-21601)),
                       dict(starterCache=dict(self.marker['starterCache'], at=c.time.time()+600)),
                       dict(starterCache=dict(self.marker['starterCache'], starters=dict(self.rules,position=[])))]:
            with patch.object(self.watch,'get',side_effect=c.MFLReadExhausted()), patch.object(c.urllib.request,'urlopen',return_value=io.BytesIO(json.dumps(dict(self.marker,**change)).encode())) as fetch:
                error = self.watch.get.side_effect
                error.__cause__ = TimeoutError()
                with self.assertRaises(c.MFLReadExhausted): self.watch.starter_rules(16)
                fetch.assert_called_once()

    def test_no_extra_read_on_success_or_rate_limit(self):
        with patch.object(c.urllib.request,'urlopen') as fetch:
            with patch.object(self.watch,'get',return_value=dict(starters=self.rules)):
                self.assertEqual(self.watch.starter_rules(16),self.rules)
            error=c.MFLReadExhausted()
            error.__cause__=c.urllib.error.HTTPError('url',429,'limit',{},None)
            with patch.object(self.watch,'get',side_effect=error), self.assertRaises(c.MFLReadExhausted):
                self.watch.starter_rules(16)
            fetch.assert_not_called()
