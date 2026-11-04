"""Asset setup works offline and never replaces a model with unverified bytes."""
import contextlib
import hashlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
spec = importlib.util.spec_from_file_location('isharah_asset_setup', ROOT / 'scripts/download_assets.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class AssetSetupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = b'authorized synthetic model bytes' * 100
        self.name = 'models/test.onnx'
        self.destination = self.root / self.name
        assets = ((self.name, hashlib.sha256(self.data).hexdigest()),)
        patcher = mock.patch.object(setup, 'ASSETS', assets)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()

    def run_setup(self, source=''):
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            return setup.main(self.root, source)

    def fake_download(self, data):
        opener = mock.Mock()
        opener.open.return_value = io.BytesIO(data)
        return mock.patch.object(setup.urllib.request, 'build_opener', return_value=opener), opener

    def test_verified_local_model_never_opens_network_or_requires_a_source(self):
        self.destination.parent.mkdir()
        self.destination.write_bytes(self.data)
        with mock.patch.object(setup.urllib.request, 'build_opener') as build:
            self.assertEqual(self.run_setup(), 0)
            build.assert_not_called()
        self.assertEqual(self.destination.read_bytes(), self.data)

    def test_missing_model_without_source_stops_without_network_or_new_directories(self):
        with mock.patch.object(setup.urllib.request, 'build_opener') as build:
            self.assertEqual(self.run_setup(), 1)
            build.assert_not_called()
        self.assertIn(self.name, self.stderr.getvalue())
        self.assertIn('No download source', self.stderr.getvalue())
        self.assertFalse(self.destination.parent.exists())

    def test_explicit_https_source_installs_verified_model(self):
        patcher, opener = self.fake_download(self.data)
        with patcher:
            self.assertEqual(self.run_setup('https://assets.example.invalid/isharah/v1'), 0)
        self.assertEqual(self.destination.read_bytes(), self.data)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, 'https://assets.example.invalid/isharah/v1/' + self.name)
        self.assertEqual(opener.open.call_args.kwargs['timeout'], 90)
        self.assertEqual(list(self.destination.parent.iterdir()), [self.destination])

    def test_environment_source_is_used_only_when_needed(self):
        patcher, opener = self.fake_download(self.data)
        with patcher, mock.patch.dict(setup.os.environ, {'ISHARAH_ASSET_BASE_URL': 'https://assets.example.invalid/v1/'}):
            with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
                self.assertEqual(setup.main(self.root), 0)
        self.assertEqual(opener.open.call_args.args[0].full_url, 'https://assets.example.invalid/v1/' + self.name)

    def test_bad_hash_keeps_existing_file_and_removes_temporary_download(self):
        self.destination.parent.mkdir()
        self.destination.write_bytes(b'existing invalid file')
        patcher, _ = self.fake_download(b'wrong model' * 300)
        with patcher:
            self.assertEqual(self.run_setup('https://assets.example.invalid/'), 1)
        self.assertEqual(self.destination.read_bytes(), b'existing invalid file')
        self.assertEqual(list(self.destination.parent.iterdir()), [self.destination])

    def test_oversized_download_is_removed_without_installing(self):
        patcher, _ = self.fake_download(self.data)
        with patcher, mock.patch.object(setup, 'MAX_ASSET_BYTES', 100):
            self.assertEqual(self.run_setup('https://assets.example.invalid/'), 1)
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.destination.parent.iterdir()), [])

    def test_rejects_unsafe_or_credential_bearing_urls_without_echoing_them(self):
        sources = ('http://assets.example.invalid/', 'https://user:private-secret@example.invalid/',
                   'https://assets.example.invalid/?token=private-secret',
                   'https://assets.example.invalid/#private-secret',
                   'https://assets.example.invalid/?', 'https://assets.example.invalid/#',
                   'https://assets.example.invalid:bad/', 'file:///tmp/models/',
                   'https://assets.example.invalid/back\\slash', 'https://assets.example.invalid/space here')
        with mock.patch.object(setup.urllib.request, 'build_opener') as build:
            for source in sources:
                with self.subTest(source=source):
                    self.assertEqual(self.run_setup(source), 1)
            build.assert_not_called()
        self.assertNotIn('private-secret', self.stderr.getvalue())
        self.assertFalse(self.destination.parent.exists())

    def test_exception_does_not_leak_source_details_or_keep_temporary_file(self):
        opener = mock.Mock()
        opener.open.side_effect = OSError('private source detail')
        with mock.patch.object(setup.urllib.request, 'build_opener', return_value=opener):
            self.assertEqual(self.run_setup('https://assets.example.invalid/'), 1)
        self.assertNotIn('private source detail', self.stderr.getvalue())
        self.assertEqual(list(self.destination.parent.iterdir()), [])

    def test_https_redirect_cannot_downgrade_to_http(self):
        request = setup.urllib.request.Request('https://assets.example.invalid/model')
        with self.assertRaises(ValueError):
            setup.HTTPSRedirectsOnly().redirect_request(
                request, None, 302, 'redirect', {}, 'http://assets.example.invalid/model'
            )


if __name__ == '__main__':
    unittest.main()
