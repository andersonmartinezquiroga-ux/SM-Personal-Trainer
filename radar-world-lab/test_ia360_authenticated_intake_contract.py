"""Offline authenticated intake contract regression tests."""
import unittest
from ia360_authenticated_intake_contract import prepare_task, INSERT_SQL

class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.payload={"specialist":"radar","intent":"Prepare synthetic lab review","idempotency_key":"test-123456"}
    def test_valid_is_review_only(self):
        result=prepare_task(self.payload,"owner-session-1")
        self.assertTrue(result["approval_required"])
        self.assertEqual(result["status"],"queued")
        self.assertEqual(len(result["idempotency_hash"]),64)
    def test_required_uuid_generated_by_sql(self):
        self.assertIn('gen_random_uuid()',INSERT_SQL)
        self.assertIn('ON CONFLICT (owner_id,idempotency_hash) DO NOTHING',INSERT_SQL)
    def test_idempotency(self):
        self.assertEqual(prepare_task(self.payload,"owner-1")["idempotency_hash"],
                         prepare_task(self.payload,"owner-1")["idempotency_hash"])
        self.assertNotEqual(prepare_task(self.payload,"owner-1")["idempotency_hash"],
                            prepare_task(self.payload,"owner-2")["idempotency_hash"])
    def test_client_cannot_set_owner_or_approval(self):
        for field,value in (("owner_id","other"),("approval_required",False),("status","succeeded")):
            with self.subTest(field=field),self.assertRaises(ValueError):
                prepare_task({**self.payload,field:value},"owner-1")
    def test_rejects_ambiguous_verified_owner(self):
        for owner in (" owner-1", "owner-1 ", "owner"+chr(10)+"1", "owner"+chr(9)+"1", "owner"+chr(127)+"1", " "):
            with self.subTest(owner=repr(owner)), self.assertRaises(ValueError):
                prepare_task(self.payload,owner)
    def test_rejects_untrusted_or_invalid(self):
        for payload in ({**self.payload,"specialist":"cloud"},
                        {**self.payload,"intent":""},
                        {**self.payload,"idempotency_key":"bad key"}):
            with self.assertRaises(ValueError):
                prepare_task(payload,"owner-1")
        with self.assertRaises(ValueError):
            prepare_task(self.payload,"")
if __name__=="__main__":
    unittest.main()
