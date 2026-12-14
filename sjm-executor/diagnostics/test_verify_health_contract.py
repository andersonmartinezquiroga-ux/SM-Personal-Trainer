import unittest
from verify_health_contract import EXPECTED, validate

class TestHealthContract(unittest.TestCase):
    release = "93da33ddd72b1fabc3b35b2f7cd1350f287138dc"

    def result(self, *, status=200, expected=None, **changes):
        payload = dict(EXPECTED, release_commit=self.release, approved_case_count=1)
        payload.update(changes)
        return validate(payload, status, self.release if expected is None else expected, 2)

    def test_matches_current_contract(self):
        self.assertIsNone(self.result())

    def test_failed_http_is_not_readiness(self):
        self.assertEqual(self.result(status=503), "unexpected_http_status")

    def test_legacy_contract_is_not_current(self):
        self.assertEqual(self.result(version="application-gated-submit-v4"), "unexpected_version")

    def test_other_release_is_not_current(self):
        self.assertEqual(self.result(release_commit="a"*40), "unexpected_release_commit")

    def test_unrestricted_submission_is_not_current(self):
        self.assertEqual(self.result(external_submission="on"), "unexpected_external_submission")

    def test_count_strictly_bounded(self):
        for value in [None, True, -1, 3, "1", 1.0]:
            with self.subTest(value=value):
                self.assertEqual(self.result(approved_case_count=value), "approved_case_count_out_of_bounds")

    def test_bad_release_configuration_fails_closed(self):
        self.assertEqual(self.result(expected=""), "invalid_expected_release")

    def test_no_payload_is_not_evidence(self):
        self.assertEqual(validate([], 200, self.release, 2), "invalid_response")

if __name__ == "__main__":
    unittest.main()
