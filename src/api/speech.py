"""Speech with the Mac's own voices, synthesized on this computer.

Why this exists: Chrome on macOS lists the Arabic system voice "Majed" but speaks
Arabic text with the default English voice instead, which produces silence
(UAT-02 diagnosis). The macOS `say` command uses Majed correctly. The browser
therefore asks this local server for audio; no text leaves the computer.

On systems without `say`, both functions report "no voices" and the page falls
back to the browser's own speech voices.
"""
import re
import shutil
import subprocess
import tempfile
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

MAX_TEXT_LENGTH = 1000
SUPPORTED_LANGUAGES = ('ar', 'en')

# One rendering at a time, plus one waiting. Further requests are refused (HTTP 429)
# instead of queued, so speech work can never pile up beside camera recognition.
MAX_ADMITTED = 2
_admission = threading.BoundedSemaphore(MAX_ADMITTED)
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='speech')

# One line of `say -v '?'`, e.g. "Majed               ar_001   # مرحبًا! اسمي ماجد."
VOICE_LINE = re.compile(r'^(?P<name>.+?)\s{2,}(?P<locale>[a-z]{2,3}_[A-Za-z0-9]+)\s+#')


def parse_voice_list(output: str) -> dict[str, list[str]]:
    """Group installed voice names by language: {'ar': [...], 'en': [...]}."""
    voices = {language: [] for language in SUPPORTED_LANGUAGES}
    for line in output.splitlines():
        match = VOICE_LINE.match(line)
        if match:
            language = match['locale'].split('_')[0]
            if language in voices:
                voices[language].append(match['name'].strip())
    return voices


@lru_cache(maxsize=1)
def installed_voices() -> dict[str, list[str]]:
    """Voices the operating system can actually speak with (empty if `say` is unavailable)."""
    say = shutil.which('say')
    if say is None:
        return {language: [] for language in SUPPORTED_LANGUAGES}
    result = subprocess.run([say, '-v', '?'], capture_output=True, text=True, timeout=10, check=True)
    return parse_voice_list(result.stdout)


def synthesize(text: str, voice: str) -> bytes:
    """Return WAV audio of `text` spoken by `voice`. Callers must validate both first."""
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / 'speech.wav'
        # Text is passed on stdin ("-f -") so it can never be read as a command-line option.
        subprocess.run(
            [shutil.which('say'), '-v', voice, '-o', str(output),
             '--file-format=WAVE', '--data-format=LEI16@22050', '-f', '-'],
            input=text, text=True, capture_output=True, timeout=30, check=True,
        )
        return output.read_bytes()


def try_admit() -> bool:
    """Reserve a speech slot without waiting. Every True must be followed by submit()."""
    return _admission.acquire(blocking=False)


def submit(text: str, voice: str) -> Future:
    """Render on the speech worker. The admitted slot is released when rendering ends, or
    when a still-queued job is cancelled; never earlier, even if the HTTP request goes away."""
    future = _worker.submit(synthesize, text, voice)
    future.add_done_callback(lambda _: _admission.release())
    return future
