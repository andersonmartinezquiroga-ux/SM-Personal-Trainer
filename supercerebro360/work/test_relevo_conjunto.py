"""Joint regression: Aux01 model readiness and Aux07 opt-in IA360 memory share one server."""
import http.client
import json
import tempfile
import threading
import unittest

from local_chat import make_chat
from private_chat_memory import PrivateChatMemory
from probe_local import readiness
from work_panel import make_server


class CombinedReadinessAndMemory(unittest.TestCase):
    def test_readiness_and_voluntary_memory_coexist_without_enabling_inference_claim(self):
        token = 'joint-lab-session-key-' + ('x' * 32)
        thread_id = 'a' * 32
        model_calls = []

        def model_send(path, payload=None):
            if path == '/api/tags':
                return {'models': [{'name': 'qwen3:4b'}]}
            if path != '/api/chat':
                raise AssertionError('unexpected local model path')
            model_calls.append(payload)
            return {'model': 'qwen3:4b', 'done': True, 'done_reason': 'stop',
                    'message': {'content': '{"answer":"recuerdo sintético"}'}}

        with tempfile.TemporaryDirectory() as root:
            memory = PrivateChatMemory(root, b'm' * 32)
            chat = make_chat('qwen3:4b', send=model_send, memory=memory)
            catalog = lambda path: {'models': [{'name': 'qwen3:4b'}]}
            with make_server(None, None, None, token, chat=chat, chat_memory=memory,
                             model_readiness=lambda: readiness('qwen3:4b', send=catalog)) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()

                def request(method, path, body=None, authorized=True):
                    conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                    headers = {'Origin': 'http://127.0.0.1:' + str(server.server_port)}
                    if authorized:
                        headers['Authorization'] = 'Bearer ' + token
                    if body is not None:
                        headers['Content-Type'] = 'application/json'
                    try:
                        conn.request(method, path, None if body is None else json.dumps(body), headers)
                        response = conn.getresponse()
                        raw = response.read().decode()
                        return response.status, raw
                    finally:
                        conn.close()

                try:
                    status, page = request('GET', '/ia360/')
                    self.assertEqual(status, 200)
                    self.assertIn('id="ia-memory"', page)

                    status, _ = request('POST', '/api/model-readiness', {}, authorized=False)
                    self.assertEqual(status, 401)
                    status, raw = request('POST', '/api/model-readiness', {})
                    self.assertEqual(status, 200)
                    report = json.loads(raw)
                    self.assertEqual(report['state'], 'model_listed')
                    self.assertIs(report['inference_verified'], False)

                    status, raw = request('POST', '/api/chat-memory', {
                        'question': 'La clave sintética es ALFA',
                        'conversation': thread_id,
                        'use_memory': False,
                        'retain': True,
                    })
                    self.assertEqual(status, 200)
                    self.assertEqual(json.loads(raw)['answer'], 'recuerdo sintético')

                    status, raw = request('POST', '/api/chat-memory', {
                        'question': '¿Qué dato se guardó?',
                        'conversation': thread_id,
                        'use_memory': True,
                        'retain': False,
                    })
                    self.assertEqual(status, 200)
                    self.assertEqual(json.loads(raw)['model'], 'qwen3:4b')
                    self.assertEqual(len(model_calls), 2)
                    self.assertTrue(any(m.get('content') == 'La clave sintética es ALFA'
                                        for m in model_calls[-1]['messages']))
                    self.assertIs(report['inference_verified'], False)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)


if __name__ == '__main__':
    unittest.main(verbosity=2)
