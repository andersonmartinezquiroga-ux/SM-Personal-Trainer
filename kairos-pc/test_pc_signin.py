import json, tempfile, unittest, uuid
from pathlib import Path
from unittest.mock import MagicMock, Mock
from pc_signin import sign_in, BASE_URL, PUBLISHABLE_KEY
from pc_heartbeat import local_device_id

class LocalSignInTests(unittest.TestCase):
    def test_direct_auth_and_no_refresh_token_returned(self):
        opener=MagicMock()
        response=opener.open.return_value.__enter__.return_value
        response.status=200
        response.read.return_value=json.dumps({"access_token":"synthetic.token.only1234567","refresh_token":"never-retain"}).encode()
        self.assertEqual(sign_in("owner@example.invalid","synthetic-password",opener),"synthetic.token.only1234567")
        req=opener.open.call_args.args[0]
        self.assertEqual(req.full_url,BASE_URL+"/auth/v1/token?grant_type=password")
        self.assertEqual(req.get_header("Apikey"),PUBLISHABLE_KEY)
        self.assertEqual(json.loads(req.data),{"email":"owner@example.invalid","password":"synthetic-password"})
        self.assertEqual(req.get_method(),"POST")
    def test_bad_input_never_calls_network(self):
        for email,password in (("bad","pw"),("owner@example.invalid",""),("a @b.com","pw")):
            opener=Mock()
            with self.assertRaises(ValueError):
                sign_in(email,password,opener)
            opener.open.assert_not_called()
    def test_malformed_session_fails_closed(self):
        for payload in ({},{"access_token":"short"},[],{"access_token":"bad token.a.b"}):
            opener=MagicMock()
            response=opener.open.return_value.__enter__.return_value
            response.status=200
            response.read.return_value=json.dumps(payload).encode()
            with self.assertRaises(ValueError):
                sign_in("owner@example.invalid","synthetic-password",opener)
    def test_only_random_id_is_saved_and_reused(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"KAIRÓS"
            first=local_device_id(folder)
            self.assertEqual(uuid.UUID(first).version,4)
            self.assertEqual(local_device_id(folder),first)
            self.assertEqual(list(folder.iterdir()),[folder/"device-id.txt"])
            self.assertEqual((folder/"device-id.txt").read_text(),first)
    def test_corrupt_id_never_replaced_silently(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            path=folder/"device-id.txt"
            path.write_text("invalid")
            with self.assertRaises(ValueError):
                local_device_id(folder)
            self.assertEqual(path.read_text(),"invalid")
