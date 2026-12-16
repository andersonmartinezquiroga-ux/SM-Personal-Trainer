import json
import tempfile
import unittest
from http.client import HTTPConnection
from threading import Thread

from private_qwen_gateway import build_private_gateway


class PrivateGatewayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = tmp.name + "/lab.db"
        self.keys = {"ia360": "i"*32, "kairos360": "k"*32}
        self.env = {"SJM_LOCAL_QWEN_MODEL": "qwen3:4b", "GROQ_API_KEY": "unused"}
        self.calls = []

    def send(self, url, key, payload):
        self.calls.append((url, key, payload["model"]))
        return {"choices": [{"message": {"content": "respuesta sintética"}}]}

    def gateway(self, send=None):
        return build_private_gateway(self.db, self.keys, env=self.env, send=send or self.send)

    def test_http_and_scoped_memory_after_reopen(self):
        with self.gateway().server() as server:
            thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            conn = HTTPConnection(*server.server_address, timeout=4)
            try:
                conn.request("POST", "/v1/chat", b'{"text":"ensayo360"}',
                             {"Authorization": "Bearer " + self.keys["ia360"]})
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                result = json.loads(response.read())
            finally:
                conn.close()
                server.shutdown()
                thread.join()
        self.assertFalse(result["external_allowed"])
        self.assertGreaterEqual(result["attempts"], 3)
        self.assertEqual(self.calls, [("http://127.0.0.1:11434/v1/chat/completions",
                                       None, "qwen3:4b")] * result["attempts"])
        memory = self.gateway().service.memory
        hits = memory.search("lab-owner", "ia360", "ensayo360")
        self.assertIn(result["task_id"], json.dumps(hits))
        self.assertFalse(memory.search("lab-owner", "kairos360", "ensayo360"))

    def test_no_model_call_on_bad_auth(self):
        self.assertEqual(self.gateway().dispatch("POST", "/v1/chat", None, b'{"text":"x"}')[0], 401)
        self.assertFalse(self.calls)

    def test_failure_remains_pending_locally(self):
        def fail(*args):
            self.calls.append(args[0])
            raise TimeoutError()
        code, body = self.gateway(fail).dispatch("POST", "/v1/chat",
            "Bearer " + self.keys["ia360"], b'{"text":"ensayo360"}')
        self.assertEqual(code, 503)
        self.assertEqual(set(self.calls), {"http://127.0.0.1:11434/v1/chat/completions"})
        self.assertIn(body["task_id"], self.gateway().service.memory.pending("lab-owner", "ia360"))

    def test_reject_unrelated_or_cloud_models(self):
        for name in ("", "notqwen", "qwen/other", "qwen3:cloud", "qwen3-4b-cloud"):
            self.env["SJM_LOCAL_QWEN_MODEL"] = name
            with self.assertRaises(ValueError):
                self.gateway()
