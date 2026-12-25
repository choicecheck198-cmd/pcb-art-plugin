"""Local UI. Uploaded pixels are processed in memory on the loopback interface."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from .eda import write_board
from .geometry import build_geometry
from .pipeline import ROOT, analyze

ANALYSIS_LOCK = Lock()


def png_data(pixels):
    stream = BytesIO()
    Image.fromarray(pixels).save(stream, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode('ascii')


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, mime, body):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def json_reply(self, status, payload):
        self.reply(status, 'application/json; charset=utf-8',
                   json.dumps(payload, ensure_ascii=False).encode('utf-8'))

    def do_GET(self):
        routes = {
            '/': ('index.html', 'text/html; charset=utf-8'),
            '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
            '/style.css': ('style.css', 'text/css; charset=utf-8'),
        }
        target = routes.get(self.path)
        if target is None:
            self.send_error(404)
            return
        filename, mime = target
        self.reply(200, mime, (ROOT/'web'/filename).read_bytes())

    def do_POST(self):
        route = urlsplit(self.path)
        if route.path != '/analyze':
            self.send_error(404)
            return
        origin = self.headers.get('Origin')
        if origin and origin != 'http://127.0.0.1:8765':
            self.send_error(403)
            return
        if self.headers.get('Content-Type') != 'application/octet-stream':
            self.send_error(415)
            return
        query = parse_qs(route.query, keep_blank_values=True)
        write = query.get('write', ['0'])
        if write not in (['0'], ['1']):
            self.send_error(400)
            return
        if write == ['1'] and (not origin or self.headers.get('Host') != '127.0.0.1:8765'):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 12*1024*1024:
                raise ValueError('请选择不超过 12 MB 的图片。')
            mask, = query.get('mask', [])
            payload = self.rfile.read(length)
            with ANALYSIS_LOCK, Image.open(BytesIO(payload)) as image:
                analysis = analyze(image, mask)
                geometry = build_geometry(analysis)
        except (ValueError, OSError, Image.DecompressionBombError) as err:
            self.json_reply(400, {'error': str(err) or '无法解析图片或参数。'})
            return
        analysis.report['geometry'] = geometry['summary']
        result = dict(
            original=png_data(analysis.original), regions=png_data(analysis.partition),
            matched=png_data(analysis.mapped), report=analysis.report, geometry=geometry,
        )
        if write == ['1']:
            result['board'] = write_board(geometry)
        self.json_reply(200, result)


def main():
    with ThreadingHTTPServer(('127.0.0.1', 8765), Handler) as server:
        print('PCB artwork: http://127.0.0.1:8765/', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
