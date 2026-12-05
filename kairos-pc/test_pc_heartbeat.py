import json, unittest
from unittest.mock import Mock, MagicMock
from pc_heartbeat import heartbeat, NoRedirect, URL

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
