"""UI preview only. Never returns artificial model predictions."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/health':
            return self.reply(json.dumps({'ready': False, 'message': 'معاينة الواجهة فقط. شغّل Start-Isharah.command لتفعيل نموذج التعرّف.'}, ensure_ascii=False).encode(), 'application/json; charset=utf-8')
        if path == '/api/vocabulary':
            labels = json.loads((ROOT / 'data/KARSL-502_Labels.json').read_text(encoding='utf-8'))
            words = [{'ar': str(ar), 'en': str(en)} for ar, en in zip(labels['AR_WORDS'], labels['EN_WORDS'], strict=True)]
            return self.reply(json.dumps({'words': words}, ensure_ascii=False).encode(), 'application/json; charset=utf-8')
        if path in ('/', '/live-signs'):
            path = '/static/index.html'
        if not path.startswith('/static/'):
            self.send_error(404)
            return
        file = (ROOT / path.lstrip('/')).resolve()
        if not file.is_relative_to(ROOT / 'static') or not file.is_file():
            self.send_error(404)
            return
        mime = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml', '.json': 'application/json'}.get(file.suffix, 'application/octet-stream')
        return self.reply(file.read_bytes(), mime)

    def reply(self, data, mime):
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    print('UI preview only: http://127.0.0.1:8765', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8765), Preview).serve_forever()
