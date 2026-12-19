import unittest
from ia360_recovery_http_contract import recovery_response

class RecoveryHTTPTests(unittest.TestCase):
    def test_session_expired_has_priority(self):
        self.assertEqual(recovery_response(authenticated=False,dependency_available=False)["http_status"],401)
    def test_dependency_failure_does_not_resubmit(self):
        result=recovery_response(authenticated=True,dependency_available=False)
        self.assertEqual(result["http_status"],503)
        self.assertFalse(result["body"]["resubmit"])
    def test_missing_receipt_is_503(self):
        self.assertEqual(recovery_response(authenticated=True,dependency_available=True)["http_status"],503)
    def test_other_owner_not_found(self):
        self.assertEqual(recovery_response(authenticated=True,dependency_available=True,receipt={"state":"not_found"})["http_status"],404)
    def test_approval_never_becomes_success(self):
        result=recovery_response(authenticated=True,dependency_available=True,receipt={"state":"needs_approval"})
        self.assertEqual(result["http_status"],200)
        self.assertEqual(result["body"]["state"],"needs_approval")
        self.assertFalse(result["body"]["resubmit"])
if __name__=="__main__":unittest.main()
