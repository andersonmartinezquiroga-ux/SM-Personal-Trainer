import json
import unittest
from gateway import Gateway

TOKEN_IA = "A" * 40
TOKEN_KAIROS = "B" * 40

class RecordingService:
    def __init__(self):
        self.calls = []
    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return {"status": "ok", "text": "respuesta sintetica"}

class GeminiExternalGateTests(unittest.TestCase):
    def setUp(self):
        self.service = RecordingService()
        self.gateway = Gateway(self.service, {"ia360": TOKEN_IA, "kairos360": TOKEN_KAIROS})

    def test_gateway_forces_private_local_only_call(self):
        status, result = self.gateway.dispatch(
            "POST", "/v1/chat", "Bearer " + TOKEN_IA,
            json.dumps({"text": "Responde solamente: prueba de motor gratuito."}).encode()
        )
        self.assertEqual(status, 200)
        args, kwargs = self.service.calls[0]
        self.assertEqual(args, ("lab-owner", "ia360", "Responde solamente: prueba de motor gratuito."))
        self.assertIs(kwargs.get("private"), True)
        self.assertIs(kwargs.get("allow_external"), False)
        self.assertEqual(result["status"], "ok")

    def test_age_attestation_is_not_supported_by_current_gateway_schema(self):
        status, result = self.gateway.dispatch(
            "POST", "/v1/chat", "Bearer " + TOKEN_IA,
            json.dumps({"text": "prueba", "age_confirmed_18_plus": True}).encode()
        )
        self.assertEqual(status, 400)
        self.assertEqual(result, {"error": "invalid_request"})
        self.assertEqual(self.service.calls, [])

    def test_invalid_token_never_reaches_service(self):
        status, _ = self.gateway.dispatch(
            "POST", "/v1/chat", "Bearer " + "X" * 40,
            json.dumps({"text": "prueba"}).encode()
        )
        self.assertEqual(status, 401)
        self.assertEqual(self.service.calls, [])

if __name__ == "__main__":
    unittest.main()
