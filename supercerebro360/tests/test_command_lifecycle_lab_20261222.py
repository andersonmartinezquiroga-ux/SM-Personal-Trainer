"""Offline acceptance tests for command lifecycle prototype."""
import importlib.util
from pathlib import Path
import unittest

module_path = Path(__file__).resolve().parents[1] / "command_lifecycle_lab_20261222.py"
spec = importlib.util.spec_from_file_location("command_lifecycle_lab", module_path)
lab = importlib.util.module_from_spec(spec)
import sys
sys.modules[spec.name] = lab
spec.loader.exec_module(lab)

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.queue = lab.InMemoryLabQueue()
        self.command = lab.Command("cmd-1", "corr-1", "ia360", {"task": "offline-test"})

    def test_accepts_new_command(self):
        self.assertEqual(self.queue.submit(self.command)["status"], "accepted")

    def test_duplicate_is_idempotent(self):
        self.assertEqual(self.queue.submit(self.command), self.queue.submit(self.command))

    def test_conflicting_duplicate_is_rejected(self):
        self.queue.submit(self.command)
        with self.assertRaises(ValueError):
            self.queue.submit(lab.Command("cmd-1", "corr-1", "ia360", {"task": "changed"}))

    def test_missing_identity_is_rejected(self):
        with self.assertRaises(ValueError):
            self.queue.submit(lab.Command("", "corr-1", "ia360", {}))

    def test_blocked_requires_reason(self):
        self.queue.submit(self.command)
        with self.assertRaises(ValueError):
            self.queue.mark_blocked("cmd-1", "")

    def test_blocked_receipt(self):
        self.queue.submit(self.command)
        receipt = self.queue.mark_blocked("cmd-1", "supabase unavailable")
        self.assertEqual(receipt["status"], "blocked")
        self.assertEqual(receipt["correlation_id"], "corr-1")

if __name__ == "__main__":
    unittest.main()
