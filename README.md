# إشارة | Isharah — Private Edition

Private workspace: **Mohammed Almohawis** · GitHub: **@mohammedalmohawis**.

A private Arabic/English interface for camera-based recognition of isolated Arabic signs, editable Arabic or English text, and speech in the chosen language.

**Current setup (ASSET-02, 2026-11-04):** dependencies install with the launcher on an Intel Mac with Python 3.12. The four model assets are verified locally by SHA-256, with no automatic upstream download. A full local handoff includes the model files; a source-only copy requires an authorized model bundle or an explicitly configured HTTPS asset directory. At startup the server loads the ONNX checkpoint, runs it once, builds all three MediaPipe landmarkers, runs them once on a blank frame and closes them; it reports ready only if all of that succeeds. Recognition of real signing has **not** yet been confirmed on camera and no accuracy is claimed.

## Start on macOS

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

## What this edition changes

- Arabic RTL / English LTR interface, Isharah branding, and Mohammed's private workspace identity.
- One language selector: choosing English switches the interface, messages, text and speech voice to English; choosing العربية switches all of them back.
- Arabic-sign vocabulary glosses are collected in both languages. Switching output restores the corresponding draft and keeps manual edits in each language.
- Camera starts only on request and releases its tracks when stopped.
- Editable collected text and UTF-8 text export.
- Speech through the Mac's own voices via the local server (`/api/speech`), with localized, actionable errors; the browser's voices are only a fallback.
- In-memory session history; no session persistence by default.
- Searchable model vocabulary.
- Same-origin WebSocket checks, bounded frame queue, and HTTPS-compatible socket URLs.
- Clear readiness reporting; missing models never result in simulated recognition. Readiness requires the real ONNX checkpoint and all three MediaPipe landmarkers to start.
- Camera preview matches the centered square sent for recognition.
- Recognition is skipped when no hand was detected in the recent frames (the checkpoint otherwise outputs a confident word for an empty scene).
- NumPy/ONNX inference path that does not require PyTorch. PyTorch remains an optional training dependency.
- Fixed model SHA-256 integrity checks independent of the storage location.

## Language behavior

The camera always recognizes **Arabic Sign Language**, including in the English interface. Choosing English uses the model vocabulary's English label for each recognized class, collects English text, and selects an English voice. This does not recognize English/American/British signing, translate arbitrary manual text, or produce grammatical sentence translations. Existing vocabulary glosses may be literal or imperfect and have not been independently reviewed.

There is one language selector. It sets the interface, all messages, the visible text and the speech voice together. In English mode only English labels are shown; the Arabic word is not mixed in. Each recognized sign is added to both an Arabic and an English draft held in page memory, and typed edits stay in the draft where they were typed (they are never machine-translated). Switching language never deletes text; Clear session clears both drafts. Text export uses the active draft and includes its language in the filename.

**Why speech goes through the local server.** Measured in UAT-02 on this Mac (macOS 26, Intel) in an isolated Chrome 156 window, not in the owner's own browser: Chrome lists the Arabic system voice *Majed*, but a six-word Arabic sentence "finished" in about 130 ms, whereas `say -v Majed` renders the same sentence as 3.8 s of audio. Majed reading English text in Chrome took as long as the default English voice (2441 ms vs 2488 ms), while other English voices differed (2850, 3482 ms). From these timings we *infer* that this Chrome substitutes the default English voice for Majed, which cannot pronounce Arabic; we did not observe the substitution directly, and other browser/macOS versions may behave differently. The app therefore asks its own localhost server to render speech with the macOS `say` command and plays the returned WAV audio. On a system without `say`, the page falls back to the browser's voices. Audible playback still needs a person to listen; machine checks only show that audio of the expected length played to the end.

## Model and limitations

The retained recognition engine uses MediaPipe landmarks and a Spatial-Temporal Transformer exported to ONNX, with 502 word classes corresponding to KArSL-502 labels. A sequence is represented by 50 frames of 184 landmarks × 4 values. Short sequences repeat their final frame, following the existing checkpoint's inference convention.

This is **isolated-word classification**, not continuous sentence translation. Combining detected words does not translate Arabic sign-language grammar. The confidence percentage is a model output, not measured real-world accuracy. Lighting, camera framing, signer differences, movement, and vocabulary coverage can change results.

No new classifier was trained for this edition. The ONNX file in use was imported unchanged in RUN-01 (2026-11-03) and matches its pinned SHA-256. The developer's account of earlier training on another computer is recorded separately, as developer-reported and unverified, in `docs/TRAINING-NOTES.md`. The existing training and evaluation scripts are included as optional research tools and were not validated here. Training requires additional data, optional PyTorch dependencies, and the relevant dataset permissions.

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

**Model boundary.** Steps 5–6 use a pretrained Spatial-Temporal Transformer exported to ONNX and Google's MediaPipe models. This application does not train or modify them; it only prepares their input and interprets their output (training notes: `docs/TRAINING-NOTES.md`). Understanding *why* the model picks a class requires machine-learning background and the original training code under `src/modelling/` (not validated here).

## Development

```sh
npm test
.venv/bin/python -m pip install httpx        # test client only
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
python3.12 scripts/build_preview.py
```

`tests/test_runtime.py` and `tests/test_lifecycle.py` use mocks and do not depend on downloaded assets. `tests/test_real_runtime.py` runs against the real verified model files and is reported as skipped when they are absent.

The supported runtime path is `Start-Isharah.command` (pip + `requirements-runtime.txt` in `.venv`); `make run` calls it. `pyproject.toml`/`uv.lock` carry the same runtime pins for the optional Docker image and research targets. Research `make` targets use a separate `.venv-research` uv environment, need the optional PyTorch extras, and were not validated (PyTorch 2.7 publishes no Intel macOS wheels).

Reused project material is included under the direct permission reported by the recipient; see `PERMISSIONS.md`. Third-party libraries and datasets retain their own terms.
