import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from api.local_requests import is_local_page

websocket_router = APIRouter()
logger = logging.getLogger('isharah')


@websocket_router.websocket('/live-signs')
async def live_signs(websocket: WebSocket):
    # Only the app's own page on this computer may stream camera frames (see local_requests.py).
    if not is_local_page(websocket.headers.get('origin'), websocket.headers.get('host', '')):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    if getattr(websocket.app.state, 'onnx_model', None) is None:
        await websocket.send_json({'error': 'النموذج غير جاهز. أكمل إعداد التطبيق ثم أعد المحاولة.'})
        await websocket.close(code=1013)
        return
    from api.live_processing import consumer_handler, producer_handler
    client = websocket.client
    if client is None:
        await websocket.close(code=1008)
        return
    # Drop stale frames instead of building up a long inference delay.
    buffer = asyncio.Queue(maxsize=2)
    tasks = [asyncio.create_task(producer_handler(client, websocket, buffer)), asyncio.create_task(consumer_handler(client, websocket, buffer))]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            if not task.cancelled() and task.exception():
                logger.error('Recognition task stopped: %s', task.exception())
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await websocket.close()
        except (RuntimeError, WebSocketDisconnect):
            pass  # the browser already closed the socket
