# إشارة | Isharah

Application developed and maintained by **@mohammedalmohawis**.

A local computer-vision application that turns isolated Arabic signs into editable text and speech, with an Arabic/English interface.

[Arabic quick start](START-HERE-AR.md) · [Run locally](#start-on-macos) · [Code walkthrough](#developer-map) · [Component sources and licenses](docs/THIRD-PARTY-NOTICES.md)

## Application development

**@mohammedalmohawis** developed this edition's application integration, connecting live camera input to editable bilingual text and local speech. The work includes matching the camera preview to the inference crop, preserving separate language drafts, handling speech cancellation, validating runtime readiness, and closing recognition resources when sessions end. The table below connects these contributions to their implementation.

| Improvement in this edition | Implementation |
| --- | --- |
| One Arabic/English selector changes the interface, vocabulary labels, editable drafts, and speech voice together | [Page controller](static/live-signs.js), [session helpers](static/session-core.js), [translations](static/i18n.js) |
| Local Arabic/English speech through macOS voices, with request limits and localized errors | [Speech API](src/api/speech.py), [API routes](src/api/main.py) |
| Matching camera preview and inference crop, plus a guard against classifying windows with no detected hands | [Camera frames](static/live-signs.js), [recognition loop](src/api/live_processing.py) |
| Runtime readiness checks and cleanup when recognition sessions are cancelled or fail to initialize | [Startup validation](src/api/main.py), [landmarker lifecycle](src/core/mediapipe_utils.py) |
| Model-file integrity checks and controlled local asset setup | [Asset identities](src/core/assets.py), [setup script](scripts/download_assets.py) |
| Regression coverage for interface behavior, session lifecycle, runtime contracts, asset setup, and speech | [Tests](tests/) |

## Features

- Camera input with a preview that matches the square analysed by the classifier.
- One Arabic/English selector for the interface, recognized labels, editable drafts, and speech.
- Independent drafts for both languages, searchable vocabulary, session history, and UTF-8 text export.
- Speech through macOS voices, with browser voices available as a fallback.
- Runtime readiness checks, model-file integrity verification, and localized failure messages.
- Local operation with same-origin checks and bounded frame and speech queues.

## Start on macOS

**Requirements:** Python 3.12 and the four files in the authorized model bundle. The repository contains source code and labels. See [Model assets](#model-assets) for the required classifier and landmarker files.

1. Install **Python 3.12**.
2. Open `Start-Isharah.command`. Alternatively, open Terminal in this folder and run `zsh Start-Isharah.command`.
3. First launch installs Python dependencies into `.venv` and verifies the four local model assets (about 28 MB). Internet access is required for dependency installation. If assets are missing, setup lists the required paths and stops; it does not silently fetch from another repository. See Model assets below.
4. Open `http://127.0.0.1:8000`, then press **تشغيل الكاميرا** and grant camera permission.
5. The camera view shows exactly the square region the model analyses. Keep your face, upper body and hands inside it. Perform one vocabulary word at a time and pause between signs.
6. Review or edit the collected text and press **استمع إلى النص**. Speech uses the Mac's own voice (Majed for Arabic) on this computer.
7. Press **إيقاف** to release the camera. Stop the server with Control+C in Terminal.

The launcher binds to `127.0.0.1` only. It does not publish or upload the application. Do not change this binding or deploy this private build publicly without further work.

### View the interface without installing anything

Open `Preview-Isharah.html`. This is explicitly an **interface preview**; the recognition button is disabled and it does not produce sign predictions. It supports editing text, switching between Arabic and English, exporting text, and browsing the 502 vocabulary labels. Speech in the preview uses the browser's own voices; in Chrome on macOS the listed Arabic voice may be silent (see Language behavior), so judge Arabic speech only in the full app.

### Manual setup

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-runtime.txt
.venv/bin/python scripts/download_assets.py
cp .env.example .env
PYTHONPATH=src USE_CPU=1 LOCAL_DEV=1 .venv/bin/python -m api.run
```

If `8000` is already occupied, set `PORT=8001` when running the server and open `http://127.0.0.1:8001`.

### Model assets

Prefer the full local handoff, which includes the classifier under `models/` and three MediaPipe files under `landmarkers/`. Copy these four files into the same relative paths when starting from a source-only package. `src/core/assets.py` lists their exact filenames and SHA-256 hashes. `scripts/download_assets.py` keeps its historical name but now verifies local files first; all verified assets need no network connection.

**Git checkouts are source-only.** `.gitignore` excludes `models/` and `landmarkers/` (Git LFS is not used), so a clone or GitHub copy does not contain the four model files and will not start until you copy them in from the authorized local model bundle. The two small label files under `data/` are included.

Missing or corrupt files stop setup with an actionable message. Alternatively, set `ISHARAH_ASSET_BASE_URL` in the launching process environment to an **authorized HTTPS directory** containing the same `models/` and `landmarkers/` paths, then rerun setup. This is optional: no mirror has been created or selected, and `.env` alone does not configure this setup script. Do not put credentials, query tokens or fragments in the URL. Authenticated private GitHub raw links are not implemented; use the local bundle instead. Downloads keep TLS verification, a 32 MiB per-file limit, temporary-file cleanup, and hash verification before atomic replacement. A new model version needs separately reviewed hashes and contract compatibility.

## Language behavior

The camera always recognizes **Arabic Sign Language**, including in the English interface. Choosing English uses the model vocabulary's English label for each recognized class, collects English text, and selects an English voice. This does not recognize English/American/British signing, translate arbitrary manual text, or produce grammatical sentence translations. Existing vocabulary glosses may be literal or imperfect and have not been independently reviewed.

There is one language selector. It sets the interface, all messages, the visible text and the speech voice together. In English mode only English labels are shown; the Arabic word is not mixed in. Each recognized sign is added to both an Arabic and an English draft held in page memory, and typed edits stay in the draft where they were typed (they are never machine-translated). Switching language never deletes text; Clear session clears both drafts. Text export uses the active draft and includes its language in the filename.

**Local speech.** The app asks its localhost server to render text with the macOS `say` command and plays the returned WAV audio. This path was added after local checks found that Chrome's listed Arabic voice did not reliably produce Arabic audio. On a system without `say`, the page uses the browser's voices. Check audible playback on the computer used for the presentation.

## Model and limitations

The recognition engine integrates MediaPipe landmark extraction and a pretrained Spatial-Temporal Transformer exported to ONNX, with 502 classes corresponding to KArSL-502 labels. A sequence is represented by 50 frames of 184 landmarks × 4 values. Short sequences repeat their final frame, following the checkpoint's inference convention. Inference uses NumPy and ONNX Runtime. PyTorch is an optional training dependency.

At startup the server verifies the asset hashes and exercises the classifier and all three landmarkers before reporting ready. During recognition, windows without detected hands are skipped because the checkpoint can assign high confidence to an empty scene.

This is **isolated-word classification**, not continuous sentence translation. Combining detected words does not translate Arabic sign-language grammar. The confidence percentage is a model output, not measured real-world accuracy. Lighting, camera framing, signer differences, movement, and vocabulary coverage can change results.

Real-sign recognition accuracy has not been established in this edition. Verify camera recognition and audible speech on the presentation computer before relying on a demonstration.

The application runs the pretrained classifier documented in [component sources and notices](docs/THIRD-PARTY-NOTICES.md). The [training guide](docs/TRAINING-NOTES.md) describes the optional research tools and the inputs required for a new run.

## Privacy

- Camera frames travel to the application server for inference. The provided launcher keeps this on your own computer.
- This application does not intentionally save camera frames or audio. It requests no microphone access.
- Text/history stay in page memory unless you choose to export a file. Closing/reloading the page clears them.
- Speech is rendered by the Mac's own voices through the local server; text is not sent to any external service. Each request writes a short WAV file to a private temporary folder, which is deleted as soon as the audio has been read; nothing is kept. Only in the fallback (preview or no Mac voices) does the browser speak, and a browser voice may use an external service; the interface says which is in use.
- Dependency installation connects to package services. Model setup is local by default and connects to an asset host only if explicitly configured. It does not transmit camera frames.
- No analytics, external web fonts, public deployment, or GitHub publishing is configured.

## Developer map

How one recognized sign travels through the code (read top to bottom):

| Step | What happens | Where |
| --- | --- | --- |
| 1. Startup | Launcher installs dependencies, verifies the four local model files (optional explicit HTTPS source), starts the server on 127.0.0.1 | `Start-Isharah.command` → `src/api/run.py` |
| 2. Readiness | Loads the ONNX model and the three MediaPipe landmarkers once, runs them, reports `/api/health` | `src/api/main.py` (`validate_runtime`, `lifespan`) |
| 3. Page | Serves `index.html`; `IsharahApp` wires buttons, language and text | `static/index.html`, `static/live-signs.js` |
| 4. Camera → server | The browser crops the centered square, sends ~15 JPEG frames/s over a WebSocket | `live-signs.js` (`start`, `sendFrame`) → `src/api/websocket.py` |
| 5. Landmarks | Each frame becomes 184 body/face/hand points (MediaPipe) | `src/api/live_processing.py` (`consumer_handler`) → `src/core/mediapipe_utils.py` |
| 6. Prediction | Up to 50 frames of points → pretrained ONNX classifier → 502 class scores; a word is sent only when confident, repeated 3 of 5 times and a hand was seen | `src/core/onnx_inference.py`, `live_processing.py` |
| 7. Label | Class number → Arabic word and English label | `src/core/utils.py` (`AR_WORDS`, `EN_WORDS`), `data/KARSL-502_Labels.json` |
| 8. Text | The word is appended to both drafts; the active language is shown | `live-signs.js` (`handleMessage`), `static/session-core.js` |
| 9. Speech | Text → `POST /api/speech` → macOS `say` → WAV played in the page | `live-signs.js` (`speak`), `src/api/speech.py` |

All visible text lives in `static/i18n.js` (Arabic and English, same keys). Small pure helpers are in `static/session-core.js` and are unit-tested in `tests/*.test.js`; the page controller is tested against a minimal fake DOM (`tests/fake-dom.js`).

**Model boundary.** Steps 5–6 use the pretrained ONNX classifier and MediaPipe landmarkers described in [third-party notices](docs/THIRD-PARTY-NOTICES.md). The application prepares their input and interprets their output. The optional training implementation lives under `src/modelling/`; its execution requirements and evidence are covered in the [training notes](docs/TRAINING-NOTES.md).

## Development

```sh
npm test
.venv/bin/python -m pip install httpx        # test client only
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
python3.12 scripts/build_preview.py
```

`tests/test_runtime.py` and `tests/test_lifecycle.py` use mocks and do not depend on downloaded assets. `tests/test_real_runtime.py` runs against the real verified model files and is reported as skipped when they are absent.

The supported runtime path is `Start-Isharah.command` (pip + `requirements-runtime.txt` in `.venv`); `make run` calls it. `pyproject.toml`/`uv.lock` carry the same runtime pins for the optional Docker image and research targets. Research `make` targets use a separate `.venv-research` uv environment, need the optional PyTorch extras, and were not validated (PyTorch 2.7 publishes no Intel macOS wheels).

## Sources and permissions

Isharah builds on existing recognition components. Their sources are collected in [component sources and notices](docs/THIRD-PARTY-NOTICES.md). The private edition's permission basis and its verification limits are recorded in [LICENSE](LICENSE) and [PERMISSIONS.md](PERMISSIONS.md).
