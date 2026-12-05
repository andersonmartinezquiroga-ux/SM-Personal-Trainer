import json, unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, MagicMock
from pc_heartbeat import heartbeat, NoRedirect, URL, sign_in, AUTH_URL, PUBLISHABLE_KEY, local_device_id

DEVICE="7b0f4090-063d-4a33-a1bb-88cb9d392bb2"

class HeartbeatTests(unittest.TestCase):
    def fixture(self, **changes):
        data={"ok":True,"device_id":DEVICE,"scope":"heartbeat_only","last_seen_at":"2026-12-05T19:14:00Z",
              "hardware_verified":False,"remote_execution":False,**changes}
        opener=MagicMock()
        response=opener.open.return_value.__enter__.return_value
        response.status=200
        response.read.return_value=json.dumps(data).encode()
        return opener

    def test_scoped_receipt(self):
        opener=self.fixture()
        r=heartbeat(DEVICE,"synthetic-token",True,opener)
        self.assertTrue(r["connected"])
        self.assertFalse(r["hardware_verified"])
        self.assertFalse(r["remote_execution"])
        request=opener.open.call_args.args[0]
        self.assertEqual(request.full_url,URL)
        self.assertEqual(json.loads(request.data),{"device_id":DEVICE,"enroll":True})
        self.assertNotIn("synthetic-token",str(r))
        self.assertEqual(opener.open.call_args.kwargs["timeout"],15)

    def test_untrusted_ack_fails_closed(self):
        for change in ({"remote_execution":True},{"hardware_verified":True},{"device_id":"other"},
                       {"ok":False},{"scope":"shell"},{"last_seen_at":None},{"last_seen_at":123},{"last_seen_at":"bad timestamp"}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                heartbeat(DEVICE,"synthetic-token",False,self.fixture(**change))

    def test_invalid_inputs_never_use_network(self):
        for args in (("not-uuid","x",False),(DEVICE,"",True),(DEVICE,"bad\nsecret",True),(DEVICE,"x",1)):
            opener=Mock()
            with self.assertRaises(ValueError):
                heartbeat(*args,opener)
            opener.open.assert_not_called()

    def test_redirect_refused(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,"redirect",{},"https://example.invalid"))


class LocalLoginTests(unittest.TestCase):
    def fixture(self, payload, status=200):
        opener=MagicMock()
        response=opener.open.return_value.__enter__.return_value
        response.status=status
        response.read.return_value=json.dumps(payload).encode()
        return opener

    def test_login_uses_project_auth_only(self):
        opener=self.fixture({"access_token":"synthetic-access","token_type":"bearer",
                             "refresh_token":"synthetic-refresh"})
        self.assertEqual(sign_in("owner@example.invalid","synthetic-password",opener),"synthetic-access")
        req=opener.open.call_args.args[0]
        self.assertEqual(req.full_url,AUTH_URL)
        self.assertEqual(req.get_header("Apikey"),PUBLISHABLE_KEY)
        self.assertEqual(json.loads(req.data),{"email":"owner@example.invalid","password":"synthetic-password"})
        self.assertEqual(opener.open.call_args.kwargs["timeout"],15)

    def test_invalid_session_fails_closed(self):
        for payload in ({},[],{"access_token":"bad token","token_type":"bearer"},
                        {"access_token":"synthetic","token_type":"other"}):
            with self.subTest(payload=payload),self.assertRaises(ValueError):
                sign_in("owner@example.invalid","synthetic",self.fixture(payload))

    def test_invalid_input_never_reaches_network(self):
        opener=Mock()
        for email,password in (("bad","x"),("owner@example.invalid",""),(None,"x")):
            with self.assertRaises(ValueError):
                sign_in(email,password,opener)
        opener.open.assert_not_called()

    def test_http_failure(self):
        with self.assertRaises(ValueError):
            sign_in("owner@example.invalid","synthetic",self.fixture({},401))


class LocalDeviceTests(unittest.TestCase):
    def test_enrollment_persists_only_uuid(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"local"
            value=local_device_id(path,True)
            self.assertEqual(value,local_device_id(path,True))
            self.assertEqual(value,local_device_id(path,False))
            self.assertEqual(list(path.iterdir()),[path/"device-id.txt"])
            self.assertEqual((path/"device-id.txt").read_text(),value)

    def test_no_enrollment_without_consent(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"local"
            with self.assertRaises(FileNotFoundError):
                local_device_id(path,False)
            self.assertFalse(path.exists())

    def test_corrupt_id_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"device-id.txt"
            path.write_text("bad")
            with self.assertRaises(ValueError):
                local_device_id(path.parent,True)
            self.assertEqual(path.read_text(),"bad")
