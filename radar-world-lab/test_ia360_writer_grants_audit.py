"""Offline checks for the real laboratory role's inspected privilege shape."""
import unittest
from ia360_writer_grants_audit import evaluate_writer_grants, SQL

ROLE = {
    "writer_role": "ia360_lab_planner_writer",
    "can_login": True, "is_superuser": False, "can_create_role": False,
    "can_create_database": False, "can_select": True, "can_insert": True,
    "can_update": True, "can_delete": False, "can_truncate": False,
}


class WriterAuditTests(unittest.TestCase):
    def test_existing_column_grants_are_accepted(self):
        self.assertTrue(evaluate_writer_grants([ROLE])["ready"])
        self.assertIn("has_column_privilege", SQL)
        self.assertIn("approval_required", SQL)

    def test_no_table_wide_insert_required(self):
        self.assertNotIn("has_table_privilege(r.oid, 'public.ia360_superbrain_tasks_lab', 'INSERT')", SQL)

    def test_missing_required_column_permission_is_blocked(self):
        self.assertFalse(evaluate_writer_grants([{**ROLE, "can_insert": False}])["ready"])

    def test_admin_or_destructive_grants_are_blocked(self):
        for field in ("is_superuser", "can_create_role", "can_create_database",
                      "can_delete", "can_truncate"):
            with self.subTest(field=field):
                self.assertFalse(evaluate_writer_grants([{**ROLE, field: True}])["ready"])

    def test_missing_or_unexpected_role_is_blocked(self):
        self.assertFalse(evaluate_writer_grants([])["ready"])
        self.assertFalse(evaluate_writer_grants([ROLE, ROLE])["ready"])
        self.assertFalse(evaluate_writer_grants([{**ROLE, "writer_role": "neondb_owner"}])["ready"])


if __name__ == "__main__":
    unittest.main()
