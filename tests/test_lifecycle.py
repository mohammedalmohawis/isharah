"""Mock-based regressions for MediaPipe ownership through cancellation (review R1/R2).

These tests replace native MediaPipe tasks with fakes. Real-model checks live in
test_real_runtime.py.
"""
import asyncio
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from core import mediapipe_utils  # noqa: E402
from core.mediapipe_utils import LandmarkerProcessor, run_to_completion  # noqa: E402


class FakeTask:
    def __init__(self, log, name, close_error=False):
        self.log, self.name, self.close_error = log, name, close_error

    def close(self):
        self.log.append(f'close {self.name}')
        if self.close_error:
            raise RuntimeError(f'{self.name} close failed')


def wait_for(event):
    """Block a worker thread until released by the test (bounded to avoid a hung suite)."""
    if not event.wait(5):
        raise TimeoutError('test gate was not released')


class RunToCompletionTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_caller_waits_for_worker_and_discards_result(self):
        started, release, discarded = threading.Event(), threading.Event(), []

        def work():
            started.set()
            wait_for(release)
            return 'resource'

        task = asyncio.create_task(run_to_completion(None, work, discard=discarded.append))
        await asyncio.to_thread(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0.05)
        self.assertFalse(task.done(), 'cancellation must not abandon the running worker')
        task.cancel()  # repeated cancellation still keeps ownership
        await asyncio.sleep(0.05)
        self.assertFalse(task.done())
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(discarded, ['resource'])

    async def test_cancel_arriving_as_worker_completes_still_discards_result(self):
        # Review 002: the caller is cancelled after the worker finished but before the
        # caller resumed; the finished resource must still be released.
        loop, discarded = asyncio.get_running_loop(), []
        task = None

        def work():
            loop.call_soon_threadsafe(task.cancel)  # queued ahead of the result delivery
            return 'resource'

        task = asyncio.create_task(run_to_completion(None, work, discard=discarded.append))
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(discarded, ['resource'])

    async def test_discard_failure_does_not_replace_the_cancellation(self):
        started, release = threading.Event(), threading.Event()

        def work():
            started.set()
            wait_for(release)
            return 'resource'

        def discard(_):
            raise RuntimeError('close failed')

        task = asyncio.create_task(run_to_completion(None, work, discard=discard))
        await asyncio.to_thread(started.wait, 5)
        task.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_result_and_errors_pass_through_without_cancellation(self):
        self.assertEqual(await run_to_completion(None, lambda: 7), 7)

        def fail():
            raise ValueError('x')

        with self.assertRaises(ValueError):
            await run_to_completion(None, fail)


class ProcessorConstructionTests(unittest.IsolatedAsyncioTestCase):
    def patched_tasks(self, log, fail_on=None, gate=None, close_error=()):
        def factory(name):
            def create_from_options(options):
                if gate is not None and name == 'hands':
                    gate[0].set()
                    wait_for(gate[1])
                if name == fail_on:
                    raise RuntimeError(f'{name} failed')
                log.append(f'create {name}')
                return FakeTask(log, name, close_error=name in close_error)
            return SimpleNamespace(create_from_options=create_from_options)

        return mock.patch.multiple(
            mediapipe_utils.vision,
            PoseLandmarker=factory('pose'),
            FaceLandmarker=factory('face'),
            HandLandmarker=factory('hands'),
            PoseLandmarkerOptions=mock.DEFAULT,
            FaceLandmarkerOptions=mock.DEFAULT,
            HandLandmarkerOptions=mock.DEFAULT,
        )

    def test_partial_construction_failure_closes_built_tasks(self):
        log = []
        with self.patched_tasks(log, fail_on='hands'), mock.patch.object(mediapipe_utils, 'BaseOptions'):
            with self.assertRaises(RuntimeError):
                LandmarkerProcessor.create()
        self.assertEqual(log, ['create pose', 'create face', 'close pose', 'close face'])

    def test_failing_close_still_closes_every_other_task(self):
        log = []
        with self.patched_tasks(log, close_error=('pose',)), mock.patch.object(mediapipe_utils, 'BaseOptions'):
            processor = LandmarkerProcessor.create()
        with self.assertRaisesRegex(RuntimeError, 'pose close failed'):
            processor.close()
        self.assertEqual(log[-3:], ['close pose', 'close face', 'close hands'])
        self.assertTrue(processor.closed)

    def test_cleanup_failure_keeps_the_original_construction_error(self):
        log = []
        with self.patched_tasks(log, fail_on='hands', close_error=('pose',)), \
                mock.patch.object(mediapipe_utils, 'BaseOptions'):
            with self.assertRaisesRegex(RuntimeError, 'hands failed'):
                LandmarkerProcessor.create()
        self.assertEqual(log, ['create pose', 'create face', 'close pose', 'close face'])

    def test_close_is_idempotent_and_blocks_later_detection(self):
        log = []
        with self.patched_tasks(log), mock.patch.object(mediapipe_utils, 'BaseOptions'):
            processor = LandmarkerProcessor.create()
        processor.close()
        processor.close()
        self.assertEqual(log.count('close pose'), 1)
        self.assertTrue(processor.closed)
        with self.assertRaises(RuntimeError):
            processor.extract_frame_keypoints(np.zeros((8, 8, 3), dtype=np.uint8))

    async def test_cancel_during_async_construction_closes_finished_processor(self):
        log, gate = [], (threading.Event(), threading.Event())
        with self.patched_tasks(log, gate=gate), mock.patch.object(mediapipe_utils, 'BaseOptions'):
            task = asyncio.create_task(LandmarkerProcessor.create_async())
            await asyncio.to_thread(gate[0].wait, 5)
            task.cancel()
            await asyncio.sleep(0.05)
            self.assertFalse(task.done())
            gate[1].set()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(log, ['create pose', 'create face', 'create hands', 'close pose', 'close face', 'close hands'])


class ConsumerLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from api import live_processing
        self.live = live_processing
        self.sent = []
        sent = self.sent

        class Socket:
            app = SimpleNamespace(state=SimpleNamespace(onnx_model=None))

            async def send_json(self, data):
                sent.append(data)

        self.socket = Socket()
        self.client = SimpleNamespace(host='127.0.0.1', port=1)

    async def test_stop_during_extraction_waits_before_closing_models(self):
        events, started, release = [], threading.Event(), threading.Event()

        class Processor:
            def extract_frame_keypoints(self, *args):
                started.set()
                wait_for(release)
                events.append('extract finished')
                return np.zeros((184, 4)), np.zeros((184, 4))

            def close(self):
                events.append('close')

        async def create_async(*args):
            return Processor()

        motion = mock.Mock()
        motion.return_value.detect.return_value = (True, np.zeros((4, 4), dtype=np.uint8))
        buffer = asyncio.Queue()
        await buffer.put((False, np.zeros((4, 4, 3), dtype=np.uint8)))
        with mock.patch.object(self.live.LandmarkerProcessor, 'create_async', create_async), \
                mock.patch.object(self.live, 'MotionDetector', motion):
            task = asyncio.create_task(self.live.consumer_handler(self.client, self.socket, buffer))
            await asyncio.to_thread(started.wait, 5)
            task.cancel()
            await asyncio.sleep(0.05)
            self.assertEqual(events, [], 'models must stay open while a worker is detecting')
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(events, ['extract finished', 'close'])

    async def run_frames(self, hand_visible, frames=20):
        kps = np.zeros((184, 4))
        if hand_visible:
            kps[self.live.HAND_ROWS, 3] = 1.0

        class Processor:
            def extract_frame_keypoints(self, *args):
                return kps.copy(), kps.copy()

            def close(self):
                pass

        async def create_async(*args):
            return Processor()

        logits = np.full((1, 502), -10.0, dtype=np.float32)
        logits[0, 394] = 10.0
        motion = mock.Mock()
        motion.return_value.detect.return_value = (True, np.zeros((4, 4), dtype=np.uint8))
        buffer = asyncio.Queue()
        for _ in range(frames):
            await buffer.put((False, np.zeros((4, 4, 3), dtype=np.uint8)))
        await buffer.put(None)
        with mock.patch.object(self.live.LandmarkerProcessor, 'create_async', create_async), \
                mock.patch.object(self.live, 'MotionDetector', motion), \
                mock.patch.object(self.live, 'onnx_inference', return_value=logits) as inference:
            await self.live.consumer_handler(self.client, self.socket, buffer)
        return inference.call_count, [m for m in self.sent if 'detected_sign' in m]

    async def test_window_without_any_detected_hand_is_never_classified(self):
        calls, detections = await self.run_frames(hand_visible=False)
        self.assertEqual((calls, detections), (0, []))

    async def test_window_with_a_detected_hand_is_classified(self):
        calls, detections = await self.run_frames(hand_visible=True)
        self.assertGreater(calls, 0)
        self.assertEqual(len(detections), 1)

    async def test_session_setup_failure_is_reported_to_the_browser(self):
        async def create_async(*args):
            raise RuntimeError('native init failed')

        with mock.patch.object(self.live.LandmarkerProcessor, 'create_async', create_async):
            await self.live.consumer_handler(self.client, self.socket, asyncio.Queue())
        self.assertEqual(self.sent[-1]['code'], 'session_setup_failed')
        self.assertTrue(self.sent[-1]['error'])


if __name__ == '__main__':
    unittest.main()
