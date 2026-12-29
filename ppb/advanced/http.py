"""Authenticated, loopback-only job adapter. Not a multi-tenant web service."""
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from threading import Lock
from uuid import uuid4


class JobRegistry:
    def __init__(self, workbench, capacity=64):
        self.wb = workbench
        self.jobs = OrderedDict()
        self.capacity = capacity
        self.lock = Lock()

    def submit(self, action, payload):
        with self.lock:
            if action not in self.wb.operations or not isinstance(payload, dict):
                raise ValueError('Unknown action or invalid arguments')
            if len(self.jobs) >= self.capacity:
                oldest_done = next((k for k, f in self.jobs.items() if f.done()), None)
                if oldest_done is None:
                    raise RuntimeError('Job registry full')
                del self.jobs[oldest_done]
            future = self.wb.submit(action, payload)
            key = uuid4().hex
            self.jobs[key] = future
        return {'jobId': key, 'status': 'accepted'}

    def status(self, key):
        with self.lock:
            future = self.jobs.get(key)
        if future is None:
            return None
        if not future.done():
            return {'status': 'running' if future.running() else 'queued'}
        try:
            return {'status': 'completed', 'result': future.result()}
        except Exception as exc:
            return {'status': 'failed', 'error': str(exc)}


def server(workbench, port, token=None):
    token = token or os.environ.get('PPB_API_TOKEN', '')
    if len(token) < 24 or not token.isascii() or not 0 <= port <= 65535:
        raise ValueError('Set PPB_API_TOKEN to at least 24 random ASCII characters; choose a valid port')
    jobs = JobRegistry(workbench)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *args):
            pass

        def send_json(self, code, value):
            data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def authorized(self):
            found = self.headers.get('Authorization', '').encode()
            if self.headers.get('Origin') or not hmac.compare_digest(found, ('Bearer ' + token).encode()):
                self.send_json(401, {'error': 'Local bearer authorization required; browser origins are disabled'})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path == '/v1/capabilities':
                self.send_json(200, workbench.describe())
            elif self.path.startswith('/v1/jobs/'):
                state = jobs.status(self.path.removeprefix('/v1/jobs/'))
                self.send_json(200 if state else 404, state or {'error': 'Unknown job'})
            else:
                self.send_json(404, {'error': 'Unknown route'})

        def do_POST(self):
            if not self.authorized():
                return
            if self.path != '/v1/jobs':
                self.send_json(404, {'error': 'Unknown route'})
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if self.headers.get_content_type() != 'application/json' or not 1 <= size <= 512000:
                    raise ValueError('Use application/json of at most 512,000 bytes')
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict) or set(body) != {'action','args'}:
                    raise ValueError('Use {"action": "...", "args": { ... }}')
                self.send_json(202, jobs.submit(body['action'], body['args']))
            except (ValueError, TypeError, TimeoutError) as exc:
                self.send_json(400, {'error': str(exc)})
            except RuntimeError as exc:
                self.send_json(429, {'error': str(exc)})

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)
