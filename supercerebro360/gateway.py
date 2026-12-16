"""Loopback-only laboratory API. No remote inference or privileged actions."""
from uuid import uuid4
import hmac
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

APPS = ('ia360', 'kairos360')

class Gateway:
    def __init__(self, service, credentials, *, radar_reader=None):
        self.radar_reader = radar_reader
        self.service = service
        self.credentials = dict(credentials)
        if set(self.credentials) != set(APPS):
            raise ValueError('credentials required for both apps')
        if any(not isinstance(t, str) or len(t) < 32 or not t.isascii() for t in self.credentials.values()) or len(set(self.credentials.values())) != 2:
            raise ValueError('distinct strong credentials required')

    def dispatch(self, method, path, authorization, body):
        radar = (method, path) == ('GET', '/v1/radar/snapshot')
        if not radar and (method, path) != ('POST', '/v1/chat'):
            return 404, {'error': 'not_found'}
        token = authorization[7:] if isinstance(authorization, str) and authorization.startswith('Bearer ') else ''
        app = next((a for a, key in self.credentials.items() if hmac.compare_digest(token.encode(), key.encode())), None)
        if app is None:
            return 401, {'error': 'unauthorized'}
        if radar:
            if app != 'ia360':
                return 403, {'error': 'scope_denied'}
            if body != b'':
                return 400, {'error': 'unexpected_body'}
            receipt = uuid4().hex
            try:
                # Single trusted, owner-scoped server callback. No SQL from clients.
                snapshot = self.radar_reader()
                jobs = snapshot['jobs']
                if not isinstance(snapshot['snapshot_at'], str) or not snapshot['snapshot_at']:
                    raise ValueError()
                if not all(type(jobs[k]) is int for k in ('total', 'finished')):
                    raise ValueError()
                if not 0 <= jobs['finished'] <= jobs['total']:
                    raise ValueError()
                json.dumps(snapshot, allow_nan=False, ensure_ascii=False).encode()
            except Exception:
                return 503, {'receipt_id': receipt, 'error': 'snapshot_unavailable'}
            return 200, {'receipt_id': receipt, 'result': {
                'id': uuid4().hex, 'receipt_id': receipt, 'snapshot': snapshot}}
        if not isinstance(body, bytes) or len(body) > 8192:
            return 413, {'error': 'body_limit'}
        try:
            def unique_fields(pairs):
                fields = dict(pairs)
                if len(fields) != len(pairs):
                    raise ValueError('duplicate fields')
                return fields
            data = json.loads(body, object_pairs_hook=unique_fields)
            if not isinstance(data, dict) or set(data) != {'text'}:
                raise ValueError()
            question = data['text']
            if not isinstance(question, str) or not question.strip() or len(question) > 1500:
                raise ValueError()
        except (ValueError, UnicodeError):
            return 400, {'error': 'invalid_request'}
        try:
            result = self.service.run('lab-owner', app, question, allow_external=False, private=True)
            return (200 if result.get('status') == 'ok' else 503), result
        except Exception:
            return 503, {'error': 'service_unavailable'}

    def server(self, port=0):
        gateway = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                self.close_connection = True
                if (len(self.headers.get_all('Authorization', [])) > 1
                        or self.headers.get_all('Content-Length', ['0']) != ['0']
                        or 'Transfer-Encoding' in self.headers):
                    return self.reply(400, {'error': 'invalid_request'})
                self.reply(*gateway.dispatch('GET', self.path, self.headers.get('Authorization'), b''))

            def do_POST(self):
                self.close_connection = True
                self.connection.settimeout(5)
                try:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 <= size <= 8192:
                        status, result = 413, {'error': 'body_limit'}
                    elif self.headers.get('Transfer-Encoding'):
                        status, result = 400, {'error': 'invalid_request'}
                    else:
                        status, result = gateway.dispatch('POST', self.path, self.headers.get('Authorization'), self.rfile.read(size))
                except (ValueError, OSError):
                    status, result = 400, {'error': 'invalid_request'}
                self.reply(status, result)

            def reply(self, status, result):
                payload = json.dumps(result, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        return HTTPServer(('127.0.0.1', port), Handler)
