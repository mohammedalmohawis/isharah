"""Local speech endpoint (UAT-02). API tests mock the `say` command; the last class runs the
real macOS voices and is skipped elsewhere. Neither proves that a person heard the audio."""
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from api import speech  # noqa: E402

SAY_OUTPUT = """Albert              en_US    # Hello! My name is Albert.
Flo (English (UK))  en_GB    # Hello! My name is Flo.
Majed               ar_001   # مرحبًا! اسمي ماجد.
Thomas              fr_FR    # Bonjour, je m’appelle Thomas.
"""
VOICES = {'ar': ['Majed'], 'en': ['Albert', 'Flo (English (UK))']}
LOCAL = 'http://127.0.0.1:8000'


class VoiceListTests(unittest.TestCase):
    def test_groups_arabic_and_english_voices_including_names_with_spaces(self):
        self.assertEqual(speech.parse_voice_list(SAY_OUTPUT), VOICES)


class SpeechAPITests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from api.main import app
        patches = [
            mock.patch('api.main.missing_assets', return_value=['models/a.onnx']),
            mock.patch('api.speech.installed_voices', return_value=VOICES),
            mock.patch('api.speech.synthesize', return_value=b'RIFF-fake-wav'),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(app, base_url=LOCAL).__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_voices_are_listed_by_language(self):
        self.assertEqual(self.client.get('/api/voices').json(), VOICES)

    def test_same_origin_request_returns_wav_audio(self):
        response = self.client.post('/api/speech', json={'text': 'مرحبا', 'voice': 'Majed'}, headers={'origin': LOCAL})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['content-type'], 'audio/wav')
        self.assertEqual(response.content, b'RIFF-fake-wav')
        speech.synthesize.assert_called_once_with('مرحبا', 'Majed')

    def test_rejects_foreign_origin_unknown_voice_and_bad_text(self):
        foreign = self.client.post('/api/speech', json={'text': 'hi', 'voice': 'Majed'}, headers={'origin': 'https://evil.example'})
        self.assertEqual(foreign.status_code, 403)
        unknown = self.client.post('/api/speech', json={'text': 'hi', 'voice': '-o /tmp/x'})
        self.assertEqual(unknown.status_code, 422)
        self.assertEqual(self.client.post('/api/speech', json={'text': '   ', 'voice': 'Majed'}).status_code, 422)
        too_long = 'a' * (speech.MAX_TEXT_LENGTH + 1)
        self.assertEqual(self.client.post('/api/speech', json={'text': too_long, 'voice': 'Majed'}).status_code, 422)
        speech.synthesize.assert_not_called()

    def test_rejects_dns_rebinding_where_foreign_origin_and_host_match(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with TestClient(app, base_url='http://evil.example:8000') as client:
            response = client.post('/api/speech', json={'text': 'hi', 'voice': 'Majed'}, headers={'origin': 'http://evil.example:8000'})
        self.assertEqual(response.status_code, 403)
        speech.synthesize.assert_not_called()

    def test_excess_concurrent_speech_is_refused_until_a_slot_frees(self):
        taken = [speech.try_admit() for _ in range(speech.MAX_ADMITTED)]
        try:
            self.assertTrue(all(taken))
            busy = self.client.post('/api/speech', json={'text': 'hi', 'voice': 'Albert'})
            self.assertEqual(busy.status_code, 429)
            speech.synthesize.assert_not_called()
        finally:
            for _ in taken:
                speech._admission.release()
        self.assertEqual(self.client.post('/api/speech', json={'text': 'hi', 'voice': 'Albert'}).status_code, 200)

    def test_admission_slot_is_released_after_success_and_failure(self):
        for _ in range(speech.MAX_ADMITTED + 1):
            self.assertEqual(self.client.post('/api/speech', json={'text': 'hi', 'voice': 'Albert'}).status_code, 200)
        speech.synthesize.side_effect = RuntimeError('say failed')
        for _ in range(speech.MAX_ADMITTED + 1):
            self.assertEqual(self.client.post('/api/speech', json={'text': 'hi', 'voice': 'Albert'}).status_code, 500)

    def test_synthesis_failure_is_a_server_error(self):
        speech.synthesize.side_effect = RuntimeError('say failed')
        response = self.client.post('/api/speech', json={'text': 'hi', 'voice': 'Albert'})
        self.assertEqual(response.status_code, 500)


@unittest.skipIf(shutil.which('say') is None, 'macOS `say` command not available')
class RealMacVoiceTests(unittest.TestCase):
    def test_majed_renders_arabic_audio_of_plausible_length(self):
        if 'Majed' not in speech.installed_voices()['ar']:
            self.skipTest('Arabic voice Majed is not installed')
        wav = speech.synthesize('مرحبا، هذا اختبار للصوت العربي', 'Majed')
        seconds = (len(wav) - 44) / 2 / 22050  # 16-bit mono at 22,050 Hz after a 44-byte header
        self.assertEqual(wav[:4], b'RIFF')
        self.assertGreater(seconds, 1.5, 'an English voice reading Arabic text yields ~0 s; Majed yields ~3–4 s')


if __name__ == '__main__':
    unittest.main()
