import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from core.assets import missing_assets, verified_asset


class AssetTests(unittest.TestCase):
    def test_lfs_pointer_is_not_a_model(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'model.onnx'
            path.write_text('version https://git-lfs.github.com/spec/v1\n')
            self.assertFalse(verified_asset(path, hashlib.sha256(path.read_bytes()).hexdigest()))

    def test_hash_mismatch_is_not_ready(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'model.onnx'
            path.write_bytes(b'x' * 2048)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertTrue(verified_asset(path, digest))
            self.assertFalse(verified_asset(path, '0' * 64))
            self.assertEqual(len(missing_assets(Path(folder))), 4)


# The app accepts page requests only on a loopback host (src/api/local_requests.py).
LOCAL = 'http://127.0.0.1:8000'
LOCAL_SOCKET = 'ws://127.0.0.1:8000/live-signs'  # TestClient ignores base_url for sockets
FAKE_MISSING = ['models/a.onnx', 'landmarkers/b.task', 'landmarkers/c.task', 'landmarkers/d.task']


class APITests(unittest.TestCase):
    """In-process API checks. Asset state is mocked so results do not depend on the disk."""

    def setUp(self):
        patcher = mock.patch('api.main.missing_assets', return_value=list(FAKE_MISSING))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_missing_assets_show_truthful_not_ready_state_and_vocabulary(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with TestClient(app, base_url=LOCAL) as client:
            page = client.get('/')
            self.assertEqual(page.status_code, 200)
            self.assertIn('إشارة', page.text)
            self.assertIn("frame-ancestors 'none'", page.headers['content-security-policy'])
            self.assertEqual(page.headers['cache-control'], 'no-store')
            health = client.get('/api/health').json()
            self.assertFalse(health['ready'])
            self.assertEqual(health['missing_assets'], FAKE_MISSING)
            words = client.get('/api/vocabulary').json()['words']
            self.assertEqual(len(words), 502)
            self.assertTrue(all(isinstance(word['ar'], str) and word['ar'] for word in words))
            self.assertEqual(words[0]['ar'], '0')

    def test_socket_rejects_foreign_origin(self):
        from fastapi.testclient import TestClient
        from starlette.websockets import WebSocketDisconnect
        from api.main import app
        with TestClient(app, base_url=LOCAL) as client:
            with self.assertRaises(WebSocketDisconnect) as result:
                with client.websocket_connect(LOCAL_SOCKET, headers={'origin': 'https://unrelated.example'}):
                    pass
            self.assertEqual(result.exception.code, 1008)

    def test_socket_rejects_dns_rebinding_with_matching_foreign_host(self):
        from fastapi.testclient import TestClient
        from starlette.websockets import WebSocketDisconnect
        from api.main import app
        with TestClient(app, base_url='http://evil.example:8000') as client:
            with self.assertRaises(WebSocketDisconnect) as result:
                with client.websocket_connect('ws://evil.example:8000/live-signs', headers={'origin': 'http://evil.example:8000'}):
                    pass
            self.assertEqual(result.exception.code, 1008)

    def test_same_origin_receives_setup_error_when_model_missing(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with TestClient(app, base_url=LOCAL) as client:
            with client.websocket_connect(LOCAL_SOCKET, headers={'origin': LOCAL}) as socket:
                self.assertIn('error', socket.receive_json())


class ReadinessTests(unittest.TestCase):
    """Verified assets alone are not readiness: every native component must start."""

    def test_runtime_failure_after_assets_verify_is_not_ready(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with mock.patch('api.main.missing_assets', return_value=[]), \
                mock.patch('api.main.validate_runtime', side_effect=RuntimeError('landmarker failed')):
            with TestClient(app, base_url=LOCAL) as client:
                health = client.get('/api/health').json()
                self.assertFalse(health['ready'])
                self.assertEqual(health['missing_assets'], [])
                self.assertEqual(health['error'], 'RuntimeError')
                with client.websocket_connect(LOCAL_SOCKET, headers={'origin': LOCAL}) as socket:
                    self.assertIn('error', socket.receive_json())

    def test_validate_runtime_builds_and_closes_mediapipe(self):
        import numpy as np
        from api import main
        events, flags = [], {}

        class Processor:
            def extract_frame_keypoints(self, *args, **kwargs):
                events.append('extract')
                flags.update(kwargs)
            def close(self): events.append('close')

        logits = np.zeros((1, 502), dtype=np.float32)
        with mock.patch('core.onnx_inference.load_onnx_model', return_value='session'), \
                mock.patch('core.onnx_inference.onnx_inference', return_value=logits), \
                mock.patch('core.mediapipe_utils.LandmarkerProcessor.create', return_value=Processor()):
            self.assertEqual(main.validate_runtime(), 'session')
        self.assertEqual(events, ['extract', 'close'])
        self.assertEqual(flags, {'adjusted': True, 'return_both': True})

    def test_validate_runtime_closes_mediapipe_when_smoke_fails(self):
        import numpy as np
        from api import main
        processor = mock.Mock()
        processor.extract_frame_keypoints.side_effect = RuntimeError('native failure')
        with mock.patch('core.onnx_inference.load_onnx_model', return_value='session'), \
                mock.patch('core.onnx_inference.onnx_inference', return_value=np.zeros((1, 502), dtype=np.float32)), \
                mock.patch('core.mediapipe_utils.LandmarkerProcessor.create', return_value=processor):
            with self.assertRaises(RuntimeError):
                main.validate_runtime()
        processor.close.assert_called_once()


class NumericalTests(unittest.TestCase):
    def test_short_sequences_are_padded_and_long_sequences_take_recent_frames(self):
        import numpy as np
        from core.onnx_inference import onnx_inference
        captured = {}

        class Session:
            def get_inputs(self): return [SimpleNamespace(name='landmarks')]
            def get_outputs(self): return [SimpleNamespace(name='logits')]
            def run(self, _, inputs):
                captured['input'] = inputs['landmarks']
                return [np.zeros((1, 502), dtype=np.float32)]

        short = np.arange(2 * 736).reshape(1, 2, 736)
        result = onnx_inference(Session(), [short])
        self.assertEqual(result.shape, (1, 502))
        self.assertEqual(captured['input'].shape, (1, 50, 736))
        np.testing.assert_array_equal(captured['input'][0, -1], short[0, -1])
        long = np.arange(70 * 736).reshape(1, 70, 736)
        onnx_inference(Session(), [long])
        np.testing.assert_array_equal(captured['input'], long[:, -50:].astype(np.float32))
        with self.assertRaises(ValueError): onnx_inference(Session(), [np.empty((1, 0, 736))])
        with self.assertRaises(ValueError): onnx_inference(Session(), [np.full((1, 50, 736), np.nan)])

    def test_softmax_handles_large_logits_and_rejects_wrong_class_counts(self):
        import numpy as np
        from core.onnx_inference import class_probabilities
        probs = class_probabilities(np.full((1, 502), 100000.0))
        self.assertTrue(np.isfinite(probs).all())
        self.assertAlmostEqual(float(probs.sum()), 1.0, places=5)
        with self.assertRaises(ValueError): class_probabilities([1.0, 2.0])


if __name__ == '__main__':
    unittest.main()
