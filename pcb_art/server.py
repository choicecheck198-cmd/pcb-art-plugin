"""Local UI. Uploaded pixels are processed in memory on the loopback interface."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from secrets import token_urlsafe
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from .eda import diagnostic, targets, write_board
from .geometry import build_geometry
from .pipeline import ROOT, analyze

ANALYSIS_LOCK = Lock()
PREVIEWS = {}
PREVIEW_LOCK = Lock()
LOCAL_URL = 'http://127.0.0.1:8765'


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
        if route.path not in ('/analyze', '/targets', '/import', '/preview'):
            self.send_error(404)
            return
        origin = self.headers.get('Origin')
        if origin and origin != LOCAL_URL:
            self.send_error(403)
            return
        if route.path != '/analyze':
            if origin != LOCAL_URL or self.headers.get('Host') != '127.0.0.1:8765':
                self.send_error(403)
                return
            self.eda_request(route.path)
            return
        if self.headers.get('Content-Type') != 'application/octet-stream':
            self.send_error(415)
            return
        query = parse_qs(route.query, keep_blank_values=True)
        if (set(query) - {'mask', 'background', 'styleanime'}
                or len(query.get('mask', [])) != 1
                or any(query[key] not in (['0'], ['1'])
                       for key in ('background', 'styleanime') if key in query)):
            self.json_reply(400, {'error': '分区参数无效，请刷新工作台，重新选择阻焊颜色和图片。'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 12*1024*1024:
                raise ValueError('请选择不超过 12 MB 的图片。')
            mask, = query.get('mask', [])
            payload = self.rfile.read(length)
            with ANALYSIS_LOCK, Image.open(BytesIO(payload)) as image:
                analysis = analyze(image, mask, remove_background=query.get('background') == ['1'],
                                   use_styleanime=query.get('styleanime') != ['0'])
                geometry = build_geometry(analysis)
        except (ValueError, OSError, Image.DecompressionBombError) as err:
            self.json_reply(400, {'error': str(err) or '无法解析图片或参数。'})
            return
        analysis.report['geometry'] = geometry['summary']
        result = dict(
            original=png_data(analysis.original), regions=png_data(analysis.partition),
            matched=png_data(analysis.mapped), report=analysis.report, geometry=geometry,
        )
        if analysis.contour is not None:
            result['outlined'] = png_data(analysis.contour_preview())
        token = token_urlsafe(24)
        result['token'] = token
        with PREVIEW_LOCK:
            if len(PREVIEWS) >= 4:
                oldest = next((k for k, v in PREVIEWS.items() if not v.get('busy')), None)
                if oldest:
                    del PREVIEWS[oldest]
            PREVIEWS[token] = result
        self.json_reply(200, result)

    def report_error(self, status, error):
        reason, steps = diagnostic(error)
        self.json_reply(status, {'error': reason, 'steps': steps})

    def eda_request(self, path):
        if self.headers.get('Content-Type') != 'application/json':
            self.send_error(415)
            return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 4096:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if path == '/targets':
                self.json_reply(200, {'targets': targets()})
                return
            token = data['token']
            if not isinstance(token, str):
                raise ValueError()
            if path == '/import' and not isinstance(data['target'], dict):
                raise ValueError()
            with PREVIEW_LOCK:
                preview = PREVIEWS.get(token)
                if preview is None:
                    self.json_reply(409, {'error': '预览已过期或服务已重启。', 'steps': '重新选择图片生成预览。'})
                    return
                if path == '/preview':
                    self.json_reply(200, preview.copy())
                    return
                if preview.get('board'):
                    self.json_reply(409, {'error': '此预览已成功导入。', 'steps': '在 EDA 中查看已保存的图案。'})
                    return
                if preview.get('busy'):
                    self.json_reply(409, {'error': '此预览正在写入。', 'steps': '请等待写入完成，再刷新页面查看状态。'})
                    return
                preview['busy'] = True
            try:
                board = write_board(preview['geometry'], data['target'], data.get('replaceOutline') is True)
                with PREVIEW_LOCK:
                    preview['board'] = board
                    preview.pop('failure', None)
            except (RuntimeError, OSError, ValueError, KeyError, TypeError) as error:
                reason, steps = diagnostic(error)
                with PREVIEW_LOCK:
                    preview['failure'] = {'error': reason, 'steps': steps}
                self.json_reply(409, preview['failure'])
                return
            finally:
                with PREVIEW_LOCK:
                    preview['busy'] = False
            self.json_reply(200, board)
        except (ValueError, KeyError, TypeError):
            self.json_reply(400, {'error': '请求参数无效。'})
        except (RuntimeError, OSError) as error:
            self.report_error(503, error)


def main():
    with ThreadingHTTPServer(('127.0.0.1', 8765), Handler) as server:
        print('PCB artwork: http://127.0.0.1:8765/', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
