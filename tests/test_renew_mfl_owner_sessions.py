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
                    io.BytesIO(b'{"ok":true}'), io.BytesIO(b'{"ok":true}')]) as upload:
            sessions.run()
        requests = [call.args[0] for call in upload.call_args_list]
        self.assertEqual({json.loads(req.data)['league'] for req in requests}, {'ADL', 'FAFL'})
        for req in requests + [office.open.call_args.args[0]]:
            self.assertEqual(req.get_header('User-agent'), 'CHI-Team-Tools/2.0')
            self.assertFalse(req.has_header('Cookie'))
            self.assertNotIn(b'secret', req.data)
