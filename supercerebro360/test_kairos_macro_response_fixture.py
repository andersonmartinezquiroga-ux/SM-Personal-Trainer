import json
import unittest

from kairos_macro_response_fixture import MacroReceiptFixture, decode_response

LANE = "fixture-kairos-02"
POLL = {"ok": True, "connected": True, "shouldNotify": True,
        "command": {"type": "ping", "id": "ping-fixture-1", "message": "Synthetic"}}
ACK = b'{"ok":true,"acknowledged":true}'


def payload(obj):
    return json.dumps(obj, indent=2).encode()


class MacroResponseFixtureTests(unittest.TestCase):
    def test_formatted_boolean_and_ack(self):
        fixture = MacroReceiptFixture()
        receipt = fixture.poll(LANE, 200, payload(POLL))
        self.assertEqual(receipt.ack_fixture(), {"commandId": "ping-fixture-1", "result": "received"})
        confirmation = fixture.ack(LANE, receipt, 200, ACK)
        self.assertEqual(confirmation.status, "fixture_ack_confirmed")
        self.assertFalse(confirmation.physical_verified)

    def test_should_notify_string_null_integer_false_rejected(self):
        for value in ("true", 1, False, None):
            self.assertIsNone(MacroReceiptFixture().poll(LANE, 200, payload(POLL | {"shouldNotify": value})).ack_fixture())

    def test_response_status_type_size_and_utf8(self):
        for status, body in ((503, ACK), (401, ACK), ("200", ACK), (200, b""),
                             (200, b"x"*8193), (200, b"\xff"), (200, b"[]")):
            self.assertIsNone(decode_response(status, body))

    def test_duplicate_fields_and_malformed_json_are_rejected(self):
        for body in (b'{"ok":true,"ok":false}', b'{"ok":true,',
                     b'{"ok":NaN}', b'{"command":{"id":"x","id":"y"}}',
                     b'['*1200+b']'*1200):
            self.assertIsNone(decode_response(200, body))

    def test_ack_wrong_side_or_expired_does_not_confirm(self):
        fixture = MacroReceiptFixture()
        request = fixture.poll(LANE, 200, payload(POLL))
        self.assertEqual(fixture.ack("other-fixture", request, 200, ACK).status, "wrong_lane")
        self.assertEqual(fixture.ack(LANE, request, 410, ACK).status, "ack_not_verified")
        self.assertEqual(fixture.ack(LANE, request, 200, b'{"ok":true,"acknowledged":"true"}').status,
                         "ack_not_verified")
        self.assertEqual(fixture.ack(LANE, None, 200, ACK).status, "ack_not_verified")
        retry = fixture.poll(LANE, 200, payload(POLL))
        self.assertFalse(retry.notify_once_in_lab)
        self.assertEqual(retry.status, "retry_receipt")
        self.assertEqual(fixture.ack(LANE, request, 200, ACK).status, "ack_not_verified")
        self.assertEqual(fixture.ack(LANE, retry, 200, ACK).status, "fixture_ack_confirmed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
