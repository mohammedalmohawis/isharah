"""Integration checks against the real, SHA-256 verified ONNX checkpoint and MediaPipe tasks.

No mocks. Skipped (and reported as skipped) when the assets have not been downloaded.
Blank-frame runs prove native plumbing only; they say nothing about recognition accuracy.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from core.assets import ROOT, missing_assets  # noqa: E402

MISSING = missing_assets()


@unittest.skipIf(MISSING, f'real assets not downloaded: {MISSING}')
class RealRuntimeTests(unittest.TestCase):
    def test_onnx_contract(self):
        import numpy as np
        from core.onnx_inference import class_probabilities, load_onnx_model, onnx_inference
        session = load_onnx_model(ROOT / 'models' / 'STTransformer-30epochs-signs_502_s_4_6.pth.onnx')
        (model_input,), (model_output,) = session.get_inputs(), session.get_outputs()
        self.assertEqual(model_input.shape[1:], [50, 736])
        self.assertEqual(model_input.type, 'tensor(float)')
        self.assertEqual(model_output.shape[1:], [502])
        probs = class_probabilities(onnx_inference(session, [np.zeros((1, 15, 736), dtype=np.float32)]))
        self.assertAlmostEqual(float(probs.sum()), 1.0, places=4)

    def test_mediapipe_tasks_build_extract_and_close(self):
        import numpy as np
        from core.mediapipe_utils import LandmarkerProcessor
        processor = LandmarkerProcessor.create()
        try:
            self.assertIsNotNone(processor.pose_model)
            self.assertIsNotNone(processor.face_model)
            self.assertIsNotNone(processor.hands_model)
            adjusted, raw = processor.extract_frame_keypoints(np.zeros((320, 320, 3), dtype=np.uint8), -1, True, True)
            self.assertEqual(adjusted.shape, (184, 4))
            self.assertEqual(raw.shape, (184, 4))
        finally:
            processor.close()
        self.assertTrue(processor.closed)
        processor.close()  # idempotent on real native tasks
        with self.assertRaises(RuntimeError):
            processor.extract_frame_keypoints(np.zeros((320, 320, 3), dtype=np.uint8))

    def test_full_startup_validation(self):
        from api.main import validate_runtime
        self.assertIsNotNone(validate_runtime())


if __name__ == '__main__':
    unittest.main()
