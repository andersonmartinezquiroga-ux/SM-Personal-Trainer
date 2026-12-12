"""Reproducible acceptance for the bounded local document tool."""
import hashlib
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from document_tool import render_document
from deliverables import read_verified
from job_control import dispatch
from work01 import Worker
from work_panel import make_server


class ToolPureTests(unittest.TestCase):
    def test_normalized_utf8_and_literal_input(self):
        self.assertEqual(render_document('Órdenes', '<script>\r\n=7+3'),
                         'Órdenes\n\n<script>\n=7+3\n'.encode())

    def test_reject_unbounded_or_control_input(self):
        for title, body in [('bad\nheader', 'body'), ('title', 'a\0b'),
                            ('title', 'a\u202eb'), ('title', 'é' * 4097),
                            ('title', '\ud800'), ('title', '')]:
            with self.subTest(title=title, size=len(body)), self.assertRaises(ValueError):
                render_document(title, body)


class ToolAcceptance(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.worker = Worker(Path(self.t.name))

    def test_queue_dedup_role_integrity_and_download(self):
        job = self.worker.submit_document('Entrega', 'Línea\r\nDos')
        self.assertEqual(self.worker.submit_document('Entrega', 'Línea\nDos'), job)
        self.assertIsNone(read_verified(self.worker, job))
        status, audit = dispatch(self.worker, 'job-audit', {'id': job})
        self.assertEqual(status, 200)
        self.assertEqual([(a['action'], a['after']) for a in audit['audit']],
                         [('document_enqueue', 'queued')])
        self.assertIsNone(self.worker.run_once(role='01'))
        self.assertEqual(self.worker.run_once(role='06'), job)
        name, data = read_verified(self.worker, job)
        self.assertEqual(name, 'documento.txt')
        self.assertEqual(data, 'Entrega\n\nLínea\nDos\n'.encode())
        state = self.worker.status(job)
        self.assertEqual(state['evidence']['sha256'], hashlib.sha256(data).hexdigest())
        self.assertIsNone(self.worker.run_once(role='06'))
        (self.worker.root / state['evidence']['path']).write_bytes(b'not verified')
        self.assertIsNone(read_verified(self.worker, job))

    def test_loopback_has_explicit_gate_and_exact_schema(self):
        fixture_token = 'synthetic-test-only-' + 's' * 40
        srv = make_server(self.worker, None, None, fixture_token)
        self.addCleanup(srv.server_close)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        self.addCleanup(th.join, 3)
        self.addCleanup(srv.shutdown)
        base = f'http://127.0.0.1:{srv.server_port}/api/'
        token = {'Authorization': 'Bearer ' + fixture_token}

        def post(action, payload, authorized=True):
            headers = {'Content-Type': 'application/json', **(token if authorized else {})}
            return urlopen(Request(base + action, headers=headers,
                                   data=json.dumps(payload).encode()), timeout=3)

        payload = {'title': 'Acta', 'body': 'Texto literal.'}
        for data, authorized, expected in [(payload, False, 401),
                                            ({**payload, 'output': 'other.txt'}, True, 400)]:
            with self.assertRaises(HTTPError) as err:
                post('document', data, authorized)
            self.assertEqual(err.exception.code, expected)
            err.exception.close()
        self.assertIsNone(self.worker.run_once(role='06'))
        with post('document', payload) as res:
            response = json.load(res)
        self.assertEqual(response['role'], '06')
        job = response['job_id']
        self.assertEqual(self.worker.run_once(role='06'), job)
        with post('download', {'id': job}) as res:
            self.assertEqual(res.headers['Content-Disposition'],
                             'attachment; filename="documento.txt"')
            self.assertEqual(res.read(), b'Acta\n\nTexto literal.\n')


if __name__ == '__main__':
    unittest.main()
