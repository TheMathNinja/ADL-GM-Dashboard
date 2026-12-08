import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import install_ci_system_deps as deps


class AptPlanTests(unittest.TestCase):
    def test_signed_index_plan_ignores_status_output(self):
        url = deps.ARCHIVE + '/pool/r.deb'
        self.assertEqual(deps.parse_plan(f"Reading package lists...\n'{url}' r.deb 123 MD5Sum:abc"),
                         [(url, 'r.deb', 123)])

    def test_unsafe_or_incomplete_target_rejected(self):
        for text in ("'https://host/r.deb' ../r.deb 123", "'file:///etc/passwd' r.deb 1",
                     "'https://host/r.deb' r.deb 0", "'https://host/r.deb' r.deb"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                deps.parse_plan(text)

    def test_package_failover_prefers_the_signed_index_host(self):
        suffix = '/pool/r.deb'
        self.assertEqual(deps.download_urls(deps.SECURITY + suffix),
                         [base + suffix for base in (deps.SECURITY, deps.ARCHIVE, deps.AZURE, deps.FALLBACK)])
        self.assertEqual(deps.download_urls(deps.FALLBACK + suffix),
                         [deps.FALLBACK + suffix, deps.ARCHIVE + suffix, deps.AZURE + suffix])
        with self.assertRaises(ValueError):
            deps.download_urls('https://unrelated.example/ubuntu/pool/r.deb')

    @patch.object(deps.subprocess, 'run')
    def test_only_installed_packages_satisfy_the_fast_path(self, run):
        run.return_value.stdout = 'r-base\tinstalled\nr-base-dev\tconfig-files\n'
        self.assertEqual(deps.missing_packages(), deps.PACKAGES[1:])

    @patch.object(deps, 'apt_indexes')
    @patch.object(deps, 'missing_packages', return_value=[])
    @patch.object(deps.sys, 'platform', 'linux')
    def test_existing_packages_do_not_use_apt(self, missing, apt):
        deps.main()
        apt.assert_not_called()

    def test_index_refresh_falls_back_with_a_bounded_timeout(self):
        sources = []
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'ubuntu.list'
            def refresh(args, **kwargs):
                sources.append(path.read_text())
                self.assertTrue(kwargs['check'])
                self.assertEqual(kwargs['timeout'], deps.INDEX_TIMEOUT)
                if len(sources) == 1:
                    raise subprocess.TimeoutExpired(args, deps.INDEX_TIMEOUT)
            with patch.object(deps.subprocess, 'run', side_effect=refresh):
                deps.apt_indexes(path)
        self.assertIn(deps.SECURITY + ' noble-security', sources[0])
        self.assertIn(deps.FALLBACK + ' noble-security', sources[1])

    def test_short_package_download_tries_the_next_mirror(self):
        with tempfile.TemporaryDirectory() as temp:
            staging = Path(temp)
            urls = []
            def run(args, **kwargs):
                if args[0] == 'curl':
                    urls.append(args[-1])
                    self.assertIn('--max-time', args)
                    (staging / 'r.deb').write_bytes(b'abc' if len(urls) == 2 else b'a')
                return subprocess.CompletedProcess(args, 0)
            with patch.object(deps.subprocess, 'run', side_effect=run) as command:
                deps.fetch_package((deps.ARCHIVE + '/pool/r.deb', 'r.deb', 3), staging)
            self.assertEqual(urls, [deps.ARCHIVE + '/pool/r.deb', deps.AZURE + '/pool/r.deb'])
            self.assertEqual(command.call_count, 3)
