import io
import json
import os
import unittest
from unittest.mock import Mock, patch
from scripts import renew_mfl_owner_sessions as sessions


class Renewal(unittest.TestCase):
    def test_identified_site_requests_are_separate_from_mfl_login(self):
        login, office = Mock(), Mock()
        login.open.side_effect = [
            io.BytesIO(b'<status MFL_USER_ID="fixture"/>'),
            *[io.BytesIO(body) for _ in range(2) for body in
              (b'{"pendingTrades":{}}', b'{"rosters":{"franchise":[]}}')],
        ]
        office.open.return_value = io.BytesIO(b'{"ok":true,"expiresAt":123}')
        with patch.dict(os.environ, MFL_USERNAME='user', MFL_PASSWORD='secret',
                        CHI_SITE_SERVICE_TOKEN='chi', ADL_LEAGUE_OFFICE_RENEWAL_KEY='key',
                        ADL_LEAGUE_OFFICE_SITES_SERVICE_TOKEN='office',
                        ADL_LEAGUE_OFFICE_VERIFY_TEST_LEAGUE='false'), \
                patch.object(sessions.urllib.request, 'build_opener', side_effect=[login, office]), \
                patch.object(sessions.urllib.request, 'urlopen', side_effect=[
                    io.BytesIO(b'{"ok":true,"league":"ADL","trades":0,"roster":0}'),
                    io.BytesIO(b'{"ok":true,"league":"FAFL","trades":0,"roster":0}')]) as upload:
            sessions.run()
        requests = [call.args[0] for call in upload.call_args_list]
        self.assertEqual({json.loads(req.data)['league'] for req in requests}, {'ADL', 'FAFL'})
        for req in requests + [office.open.call_args.args[0]]:
            self.assertEqual(req.get_header('User-agent'), 'CHI-Team-Tools/2.0')
            self.assertFalse(req.has_header('Cookie'))
            self.assertNotIn(b'secret', req.data)

    @patch.object(sessions.time,'sleep')
    def test_outage_in_either_league(self,sleep):
        for first in ('ADL','FAFL'):
            events=[]
            def refresh(league,lid,recovery):
                events.append((league,recovery))
                if league==first and not recovery:
                    raise sessions.TemporaryExportFailure()
            self.assertEqual(sessions.refresh_leagues(refresh),[])
            self.assertEqual(events,[('ADL',False),('FAFL',False),(first,True)])
        self.assertEqual(sleep.call_count,2)
        sleep.assert_called_with(45)

    @patch.object(sessions.time,'sleep')
    def test_persistent_failure_is_visible(self,sleep):
        refresh=Mock(side_effect=sessions.TemporaryExportFailure)
        self.assertEqual(sessions.refresh_leagues(refresh),['ADL','FAFL'])
        self.assertEqual(refresh.call_count,4)
        sleep.assert_called_once_with(45)

    @patch.object(sessions.time,'sleep')
    def test_transient_get_only(self,sleep):
        u=sessions.urllib
        req=u.request.Request('https://example.org')
        op=Mock(side_effect=u.error.URLError(TimeoutError()))
        with self.assertRaises(sessions.TemporaryExportFailure):
            sessions.read_with_retry(op,req,30)
        self.assertEqual(op.call_count,3)
        with self.assertRaises(sessions.TemporaryExportFailure):
            sessions.read_with_retry(op,req,30,recovery=True)
        self.assertEqual(op.call_count,4)
        for error in [u.error.HTTPError(req.full_url,403,'denied',{},None),
                      u.error.HTTPError(req.full_url,503,'busy',{'Retry-After':'300'},None),
                      u.error.URLError(sessions.ssl.SSLCertVerificationError())]:
            op=Mock(side_effect=error)
            with self.assertRaises(RuntimeError) as caught:
                sessions.read_with_retry(op,req,30)
            self.assertNotIsInstance(caught.exception,sessions.TemporaryExportFailure)
            op.assert_called_once()
        post=u.request.Request(req.full_url,data=b'test')
        op=Mock(side_effect=TimeoutError())
        with self.assertRaises(RuntimeError) as caught:
            sessions.read_with_retry(op,post,30)
        self.assertNotIsInstance(caught.exception,sessions.TemporaryExportFailure)
        op.assert_called_once()

class PermitRecovery(unittest.TestCase):
    @patch.object(sessions.time, 'sleep')
    @patch.object(sessions, 'guarded_open')
    def test_login_permit(self, send, sleep):
        from scripts.mfl_budget import CoordinationError
        req = sessions.urllib.request.Request('https://api.myfantasyleague.com/2026/login', data=b'test')
        for cause in ('MFL coordinator unavailable', 'MFL permit deadline exceeded'):
            denied = CoordinationError(cause + '; request withheld')
            send.side_effect = [denied, io.BytesIO(b'ok')]
            self.assertEqual(sessions.owner_login(None, req), b'ok')
            sleep.assert_called_once_with(65)
            sleep.reset_mock()
            send.side_effect = [denied, denied]
            with self.assertRaises(CoordinationError):
                sessions.owner_login(None, req)
            sleep.assert_called_once_with(65)
            sleep.reset_mock()
        for error in (CoordinationError('MFL Actions secret missing; request withheld'), TimeoutError()):
            send.side_effect = [error]
            with self.assertRaises(RuntimeError):
                sessions.owner_login(None, req)
        req.redirect_dict = {}
        send.side_effect = [denied]
        with self.assertRaises(CoordinationError):
            sessions.owner_login(None, req)
        send.side_effect = [denied]
        with self.assertRaises(CoordinationError):
            sessions.read_with_retry(None, req, 45, 'private trade publication')
        sleep.assert_not_called()

class IndependentPublication(unittest.TestCase):
    @patch.object(sessions, 'publish_office_session')
    @patch.object(sessions, 'read_with_retry')
    @patch.object(sessions, 'owner_login', return_value=b'<status MFL_USER_ID="fixture"/>')
    @patch.dict(os.environ, MFL_USERNAME='u', MFL_PASSWORD='p', CHI_SITE_SERVICE_TOKEN='t',
                ADL_LEAGUE_OFFICE_VERIFY_TEST_LEAGUE='false')
    def test_upload_failure_does_not_cancel_other_league(self,login,read,office):
        for failed in ('ADL','FAFL'):
            for failure in (RuntimeError('returned HTTP 500'), b'no json', b'{"ok":false}'):
                office.reset_mock()
                posts=[]
                def send(opener,req,timeout,stage,**kwargs):
                    if req.get_method()=='GET':
                        return b'{"pendingTrades":{}}' if 'pendingTrades' in stage else b'{"rosters":{"franchise":[]}}'
                    league=json.loads(req.data)['league']
                    posts.append(league)
                    if league==failed:
                        if isinstance(failure,Exception):raise failure
                        return failure
                    return json.dumps(dict(ok=True,league=league,trades=0,roster=0)).encode()
                read.side_effect=send
                with self.assertRaisesRegex(RuntimeError,failed+' private trade publication'):
                    sessions.run()
                self.assertEqual(posts,['ADL','FAFL'])
                self.assertEqual(office.call_count,int(failed=='FAFL'))
