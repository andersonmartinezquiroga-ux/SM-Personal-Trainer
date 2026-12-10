"""Bind a candidate readback to the same provider event; does not write or send."""
import re

class FollowupBoundaryError(ValueError):
    pass

def bound_existing_events(bundle: dict, gmail_message_id: str) -> list:
    if not isinstance(gmail_message_id, str) or not re.fullmatch(r"[0-9a-f]{16}", gmail_message_id):
        raise FollowupBoundaryError("invalid_provider_message_id")
    if not isinstance(bundle, dict) or bundle.get("ok") is not True:
        raise FollowupBoundaryError("exact_readback_not_confirmed")
    if bundle.get("checked_message_id") != gmail_message_id or bundle.get("binding") != "checked_in_read_transaction":
        raise FollowupBoundaryError("readback_message_mismatch")
    events = bundle.get("existing_events")
    if not isinstance(events, list) or events:
        raise FollowupBoundaryError("dedupe_readback_not_clear")
    return events

if __name__ == "__main__":
    import unittest
    class BoundaryTests(unittest.TestCase):
        def setUp(self):
            self.a = "aaaaaaaaaaaaaaaa"
            self.b = "bbbbbbbbbbbbbbbb"
            self.bundle = {"ok": True, "checked_message_id": self.a,
                           "binding": "checked_in_read_transaction", "existing_events": []}

        def test_exact_a(self):
            self.assertEqual(bound_existing_events(self.bundle, self.a), [])

        def test_cannot_reuse_a_for_b(self):
            with self.assertRaisesRegex(FollowupBoundaryError, "readback_message_mismatch"):
                bound_existing_events(self.bundle, self.b)

        def test_missing_or_invalid_proof(self):
            for bad in ({}, {"ok": False}, {**self.bundle, "existing_events": [{}]}):
                with self.assertRaises(FollowupBoundaryError):
                    bound_existing_events(bad, self.a)

    unittest.main()
