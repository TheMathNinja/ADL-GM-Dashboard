from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import refresh_player_photos as photos
from mfl_budget import CoordinationError, _PermitUnavailable


class PhotoPermit(unittest.TestCase):
    @patch('time.sleep')
    def test_single_deferred_public_directory(self, sleep):
        with patch.object(photos,'get',side_effect=[_PermitUnavailable(), 'directory']) as get:
            self.assertEqual(photos.directory(2026),'directory')
            self.assertEqual(get.call_count,2)
            for call in get.call_args_list:
                self.assertEqual(call.args[0],'https://api.myfantasyleague.com/2026/export?TYPE=players&DETAILS=1&JSON=1')
            sleep.assert_called_once_with(65)

    @patch('time.sleep')
    def test_refusals(self, sleep):
        for error, count in [(CoordinationError(),1),(_PermitUnavailable(),2)]:
            with patch.object(photos,'get',side_effect=error) as get:
                with self.assertRaises(CoordinationError):photos.directory(2026)
                self.assertEqual(get.call_count,count)

class Season(unittest.TestCase):
    def test_january_directory(self):
        from tempfile import TemporaryDirectory
        from datetime import datetime, timezone
        with TemporaryDirectory() as tmp, patch.object(photos,'ROOT',Path(tmp)), patch('football_season.datetime') as clock, patch.dict('os.environ',clear=True):
            clock.now.return_value=datetime(2027,1,2,tzinfo=timezone.utc)
            for args, year in [([],2026),(['--year','2025'],2025)]:
                with patch.object(sys,'argv',['photos']+args), patch.object(photos,'directory',side_effect=ValueError) as read:
                    self.assertRaises(ValueError,photos.main)
                    read.assert_called_once_with(year)
