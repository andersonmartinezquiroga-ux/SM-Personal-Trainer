"""Isolated CPU lab. Only synthetic workspaces. No external actions."""
import hmac
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from supervisor import Supervisor
from work01 import Worker

ROLES = ('01', '02', '04', '06', 'other')
TOOL = {'name': 'work_status', 'description': 'Read synthetic job status only',
        'inputSchema': {'type': 'object', 'additionalProperties': False,
                        'required': ['job'], 'properties': {'job': {
                            'type': 'string', 'pattern': '^[a-f0-9]{64}$'}}}}


def fleet(root, roles=ROLES):
    if not set(roles) <= set(ROLES):
        raise ValueError('role')
    return {role: Supervisor([sys.executable, str(Path(__file__).resolve()),
                              str(root), role], delay=0.2) for role in roles}


def supervise(pool, stop):
    try:
        while not stop.is_set():
            for child in pool.values():
                if not child.tick():
                    raise RuntimeError('restart limit')
            stop.wait(.05)
    finally:
        for child in pool.values():
            child.close()


def gateway(root, stream, token):
    from acceptance_qwen_session_stability import MODEL, verify_catalog
    from probe_local import request
    from local_chat import make_chat
    from work_panel import create_sqlcipher_lab_memory, make_server
    if os.environ.get('OLLAMA_NO_CLOUD') != '1' or os.environ.get('OLLAMA_HOST') != '127.0.0.1:11434':
        raise RuntimeError('local only')
    memory = create_sqlcipher_lab_memory(root, stream)

    def pinned(path, payload=None):
        if path == '/api/chat':
            verify_catalog(MODEL)
        return request(path, payload)

    chat = make_chat(MODEL, send=pinned, memory=memory)
    return make_server(None, None, None, token, chat=chat, chat_memory=memory)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError()
    return dict(pairs)


def status_api(worker, token):
    if not re.fullmatch('[A-Za-z0-9_-]{40,128}', token):
        raise ValueError('application key')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def reply(self, code, data=None):
            raw = b'' if data is None else json.dumps(data).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            if self.headers.get_all('Host') != [host] or 'Origin' in self.headers:
                return self.reply(403)
            keys = self.headers.get_all('Authorization', [])
            if len(keys) != 1 or not hmac.compare_digest(keys[0].encode(), ('Bearer '+token).encode()):
                return self.reply(401)
            if self.path != '/api/v1/mcp':
                return self.reply(404)
            if ('Transfer-Encoding' in self.headers or self.headers.get_content_type() != 'application/json'
                    or len(self.headers.get_all('Content-Length', [])) != 1):
                return self.reply(400)
            try:
                length = int(self.headers['Content-Length'])
                if length > 4096:
                    return self.reply(413)
                if length < 1:
                    return self.reply(400)
                raw = self.rfile.read(length)
                if len(raw) != length:
                    return self.reply(400)
                msg = json.loads(raw, object_pairs_hook=unique)
                if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0':
                    return self.reply(400)
                method, p = msg['method'], msg.get('params', {})
                if method == 'notifications/initialized' and 'id' not in msg:
                    return self.reply(202)
                if type(msg['id']) not in (int, str) or not isinstance(p, dict):
                    return self.reply(400)
                result = {'jsonrpc': '2.0', 'id': msg['id']}
                if method == 'initialize':
                    data = {'protocolVersion': '2025-03-26', 'capabilities': {'tools': {}},
                            'serverInfo': {'name': 'work-lab', 'version': '1.0'}}
                elif method == 'tools/list':
                    data = {'tools': [TOOL]}
                elif method == 'tools/call':
                    if p.get('name') != TOOL['name'] or set(p) != {'name','arguments'}:
                        return self.reply(403)
                    args = p['arguments']
                    if not isinstance(args, dict) or set(args) != {'job'} or not re.fullmatch('[a-f0-9]{64}',args['job']):
                        return self.reply(400)
                    row = worker.status(args['job'])
                    data = {'content': [{'type':'text','text':row['status'] if row else 'unknown'}]}
                else:
                    result['error'] = {'code':-32601,'message':'Method not found'}
                    return self.reply(200, result)
                result['result'] = data
                return self.reply(200, result)
            except (TypeError, ValueError, KeyError, RecursionError):
                return self.reply(400)
            except TimeoutError:
                return self.reply(408)
            except Exception:
                return self.reply(503)
    return HTTPServer(('127.0.0.1',0), Handler)


if __name__ == '__main__':
    root, role = sys.argv[1:]
    if role not in ROLES:
        raise ValueError('invalid role')
    worker = Worker(root)
    parent = os.getppid()
    while os.getppid() == parent and parent != 1:
        if worker.run_once(role=role, recover_interrupted=True) is None:
            time.sleep(.15)
