import unittest
from ia360_resume_contract import prepare_resume_request,present_receipt
ID="63d0f01c-e6cc-4010-b833-4ce08c82220a"
class Tests(unittest.TestCase):
    def test_reopen_is_read_only(self):
        self.assertEqual(prepare_resume_request(ID),{"task_id":ID,"method":"GET","resubmit":False})
    def test_invalid_id_rejected(self):
        with self.assertRaises(ValueError):prepare_resume_request("not-a-uuid")
    def test_all_states_never_resubmit(self):
        for state in ("queued","leased","running","needs_approval","approval_required","succeeded","completed","failed","dead_letter","not_found","unexpected"):
            with self.subTest(state=state):
                self.assertFalse(present_receipt({"state":state})["resubmit"])
    def test_approval_is_not_success(self):
        self.assertEqual(present_receipt({"state":"needs_approval"})["state"],"needs_approval")
if __name__=="__main__":unittest.main()
