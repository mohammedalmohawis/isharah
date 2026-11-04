import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.assets import ROOT, missing_assets
from api import speech
from api.local_requests import is_local_page
from api.websocket import websocket_router


CHECKPOINT = 'STTransformer-30epochs-signs_502_s_4_6.pth.onnx'


def validate_runtime():
    """Load the classifier and prove every native component works before reporting ready."""
    import numpy as np
    from core.onnx_inference import class_probabilities, load_onnx_model, onnx_inference
    from core.mediapipe_utils import LandmarkerProcessor
    filename = os.environ.get('ONNX_CHECKPOINT_FILENAME', CHECKPOINT)
    # Only the integrity-checked checkpoint is supported in this private edition.
    if filename != CHECKPOINT:
        raise ValueError('Unsupported checkpoint: restore ONNX_CHECKPOINT_FILENAME from .env.example.')
    session = load_onnx_model(ROOT / 'models' / filename)
    class_probabilities(onnx_inference(session, [np.zeros((1, 50, 736), dtype=np.float32)]))
    # Build, exercise and release all three MediaPipe tasks once (blank frame: plumbing only).
    processor = LandmarkerProcessor.create()
    try:
        processor.extract_frame_keypoints(np.zeros((320, 320, 3), dtype=np.uint8), adjusted=True, return_both=True)
    finally:
        processor.close()
    return session


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.onnx_model = None
    app.state.readiness_error = None
    app.state.missing_assets = missing_assets()
    if not app.state.missing_assets:
        try:
            app.state.onnx_model = await asyncio.to_thread(validate_runtime)
        except Exception as error:
            logging.exception('Recognition runtime could not start')
            app.state.readiness_error = type(error).__name__
    yield
    app.state.onnx_model = None


app = FastAPI(title='Isharah — Private Edition', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
app.include_router(websocket_router)


@app.middleware('http')
async def private_headers(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Permissions-Policy'] = 'camera=(self), microphone=()'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; media-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    return response


@app.get('/')
@app.get('/live-signs')
async def interface():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/favicon.ico', include_in_schema=False)
async def favicon():
    return FileResponse(ROOT / 'static' / 'mark.svg', media_type='image/svg+xml')


@app.get('/api/health')
async def health():
    ready = app.state.onnx_model is not None
    if app.state.missing_assets:
        message = 'ملفات النموذج غير مكتملة. انقلها من حزمة النماذج إلى مجلدات المشروع، ثم شغّل Start-Isharah.command للتحقق منها.'
    elif not ready:
        message = 'تعذّر تحميل محرك التعرّف. راجع نافذة التشغيل وأعد تثبيت المتطلبات.'
    else:
        message = 'جاهز'
    return {'ready': ready, 'message': message, 'missing_assets': app.state.missing_assets, 'error': app.state.readiness_error, 'classes': 502, 'mode': 'isolated-word-recognition'}


@app.get('/api/vocabulary')
async def vocabulary():
    labels = json.loads((ROOT / 'data' / 'KARSL-502_Labels.json').read_text(encoding='utf-8'))
    return {'words': [{'ar': str(ar), 'en': str(en)} for ar, en in zip(labels['AR_WORDS'], labels['EN_WORDS'], strict=True)]}


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=speech.MAX_TEXT_LENGTH)
    voice: str = Field(min_length=1, max_length=100)


@app.get('/api/voices')
async def voices():
    """Mac system voices grouped by language; empty lists mean "use the browser's voices"."""
    try:
        return await asyncio.to_thread(speech.installed_voices)
    except Exception:
        logging.exception('Could not list system voices')
        return {language: [] for language in speech.SUPPORTED_LANGUAGES}


@app.post('/api/speech')
async def speak(body: SpeechRequest, request: Request):
    """Return WAV audio for the page's own text. Only this app's page on this computer may ask."""
    if not is_local_page(request.headers.get('origin'), request.headers.get('host', ''), origin_required=False):
        raise HTTPException(status_code=403)
    if not body.text.strip():
        raise HTTPException(status_code=422, detail='empty_text')
    installed = await asyncio.to_thread(speech.installed_voices)
    if not any(body.voice in names for names in installed.values()):
        raise HTTPException(status_code=422, detail='unknown_voice')
    if not speech.try_admit():
        raise HTTPException(status_code=429, detail='speech_busy')
    try:
        audio = await asyncio.wrap_future(speech.submit(body.text, body.voice))
    except Exception:
        logging.exception('Speech synthesis failed')
        raise HTTPException(status_code=500, detail='synthesis_failed')
    return Response(content=audio, media_type='audio/wav')
