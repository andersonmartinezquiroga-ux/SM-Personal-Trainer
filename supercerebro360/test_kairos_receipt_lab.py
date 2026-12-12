"""Controlled MacroDroid/Floot receipts. No URL or device side effects."""
from concurrent.futures import ThreadPoolExecutor
import unittest

from kairos_receipt_lab import PingReceiptLab

DEVICE = "fixture-kairos-02"
ID = "lab-ping-0001"


def poll(notify=True, kind="ping", command_id=ID, message="Synthetic hello"):
    return {"ok": True, "connected": True, "shouldNotify": notify,
            "command": {"type": kind, "id": command_id, "message": message}}


class KairosReceiptTests(unittest.TestCase):
    def setUp(self):
        self.lab = PingReceiptLab()

    def test_no_command_vs_false_with_command(self):
        packet = poll(False)
        self.assertEqual(self.lab.receive(DEVICE, 200, packet).status, "not_verified")
        packet["command"] = None
        self.assertEqual(self.lab.receive(DEVICE, 200, packet).status, "no_command")

    def test_invalid_or_unavailable_never_receives_an_ack(self):
        for response in (poll("true"), poll(1), poll(kind="open_app"), poll(command_id="bad/one"),
                         poll(message=""), poll(message="x"*513), poll(message="\ud800"),
                         poll(True) | {"connected": "true"}, {"ok": True}, []):
            with self.subTest(response=repr(response)):
                result = self.lab.receive(DEVICE, 200, response)
                self.assertEqual(result.status, "not_verified")
                self.assertIsNone(result.ack_fixture())
                self.assertFalse(result.notify_once_in_lab)
        for status in (401, 503, 400, "200"):
            self.assertEqual(self.lab.receive(DEVICE, status, poll()).status, "not_verified")

    def test_receipt_round_trip_no_physical_claim(self):
        receipt = self.lab.receive(DEVICE, 200, poll())
        self.assertTrue(receipt.notify_once_in_lab)
        self.assertEqual(receipt.ack_fixture(), {"commandId": ID, "result": "received"})
        self.assertFalse(receipt.physical_verified)
        ack = self.lab.apply_ack_fixture(DEVICE, ID, 200, {"ok": True, "acknowledged": True})
        self.assertEqual(ack.status, "fixture_ack_confirmed")
        self.assertFalse(ack.physical_verified)
        replay = self.lab.receive(DEVICE, 200, poll())
        self.assertEqual(replay.status, "duplicate_confirmed")
        self.assertIsNone(replay.ack_fixture())

    def test_ack_errors_expired_and_other_device_do_not_confirm(self):
        self.lab.receive(DEVICE, 200, poll())
        self.assertEqual(self.lab.apply_ack_fixture("other-device", ID, 200, {}).status, "wrong_lane")
        self.assertEqual(self.lab.receive("other-device", 200, poll()).status, "wrong_lane")
        accepted = {"ok": True, "acknowledged": True}
        self.assertEqual(self.lab.apply_ack_fixture(DEVICE, "wrong-id", 200, accepted).status, "unknown_receipt")
        for status, payload in ((410, accepted), (404, accepted), (503, accepted),
                                (200, {"ok": True, "acknowledged": 1})):
            self.assertEqual(self.lab.apply_ack_fixture(DEVICE, ID, status, payload).status, "ack_not_verified")
        retry = self.lab.receive(DEVICE, 200, poll())
        self.assertEqual(retry.ack_fixture(), {"commandId": ID, "result": "received"})
        self.assertFalse(retry.notify_once_in_lab)
        self.assertEqual(self.lab.apply_ack_fixture(DEVICE, ID, 200, accepted | {"duplicate": True}).status,
                         "fixture_ack_confirmed")

    def test_same_id_different_payload_rejected(self):
        self.lab.receive(DEVICE, 200, poll())
        self.assertEqual(self.lab.receive(DEVICE, 200, poll(message="Different")).status,
                         "conflicting_replay")

    def test_concurrent_replay_notifies_once(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            replies = list(pool.map(lambda _: self.lab.receive(DEVICE, 200, poll()), range(40)))
        self.assertEqual(sum(r.notify_once_in_lab for r in replies), 1)
        self.assertEqual({r.status for r in replies}, {"pending_receipt", "retry_receipt"})

    def test_bounded_state_preserves_replay_checks(self):
        small = PingReceiptLab(max_pending_ids=1)
        self.assertTrue(small.receive(DEVICE, 200, poll()).notify_once_in_lab)
        self.assertEqual(small.receive(DEVICE, 200, poll(command_id="new")).status, "receipt_capacity")
        self.assertFalse(small.receive(DEVICE, 200, poll()).notify_once_in_lab)


if __name__ == "__main__":
    unittest.main(verbosity=2)
