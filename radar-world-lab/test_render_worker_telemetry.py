"""Offline checks for Render worker observability; no database or network needed."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).with_name("render_worker_server.py").read_text()
class RenderWorkerTelemetryTests(unittest.TestCase):
    def test_health_is_read_only(self):
        tree=ast.parse(SOURCE)
        handler=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Handler")
        methods={n.name for n in handler.body if isinstance(n,ast.FunctionDef)}
        self.assertIn("do_GET",methods)
        self.assertNotIn("do_POST",methods)
        self.assertNotIn("do_PUT",methods)
        self.assertNotIn("do_DELETE",methods)
    def test_poll_errors_are_redacted(self):
        self.assertIn('type(exc).__name__',SOURCE)
        self.assertNotIn('str(exc)',SOURCE)
        self.assertIn('"autonomous_guarantee": False',SOURCE)
    def test_polling_is_bounded(self):
        self.assertIn('max(60,',SOURCE)
        self.assertIn('time.sleep(interval)',SOURCE)
if __name__=="__main__":
    unittest.main()
