"""C23: atomic quota and fail-closed boundary, real SQLite, synthetic transports."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from providers import Quota, build_core

class AtomicQuotaAcceptance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="sc360-quota-lab-")
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "quota.sqlite"
        self.q = Quota(self.path)

    def usage(self):
        with closing(sqlite3.connect(self.path)) as db:
            return dict(db.execute("select provider,n from usage"))

    def test_concurrent_independent_connections_never_exceed_cap(self):
        workers = 12
        gate = threading.Barrier(workers, timeout=10)
        # Construct separate quota objects before contention; reserve creates a
        # fresh SQLite connection and starts its actual BEGIN IMMEDIATE.
        quotas = [Quota(self.path) for _ in range(workers)]
        def request(q):
            gate.wait()
            return q.reserve("fixture-shared",3)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(request, quotas))
        self.assertEqual(results.count(True),3)
        self.assertEqual(results.count(False),9)
        self.assertEqual(self.usage(),{"fixture-shared":3})
        self.assertFalse(Quota(self.path).reserve("fixture-shared",3))
        self.assertTrue(Quota(self.path).reserve("fixture-other",1))
        self.assertEqual(self.usage(),{"fixture-shared":3,"fixture-other":1})
        print("C23 atomic: 12 attempts; 3 allowed; 9 blocked; reopened cap retained")

    def test_invalid_limit_and_identity_fail_before_reservation(self):
        for limit in (True, False, 0, -1, 1.5, "3", None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.q.reserve("fixture",limit)
        for provider in ("", "  ", None, "x"*129):
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                self.q.reserve(provider,1)
        self.assertEqual(self.usage(),{})
        print("C23 invalid parameters: zero usage rows")

    def test_two_models_share_provider_cap_even_when_transport_fails(self):
        # Fill existing provider budget to 99, then deliberately fail a mocked
        # transport. A failure conservatively consumes the final reservation.
        for _ in range(99):
            self.assertTrue(self.q.reserve("groq",100))
        calls=[]
        def synthetic_send(url,key,payload):
            calls.append(payload["model"])
            raise RuntimeError("fixture_transport_failure")
        core=build_core("investiga",self.q,env={"GROQ_API_KEY":"synthetic-not-a-real-key"},
                        send=synthetic_send,free_only_verified={"groq"})
        self.assertEqual(len(core.adapters),2)
        with self.assertRaisesRegex(RuntimeError,"fixture_transport_failure"):
            core.adapters[0].invoke("investigador","fixture")
        with self.assertRaisesRegex(RuntimeError,"daily cap"):
            core.adapters[1].invoke("investigador","fixture")
        self.assertEqual(calls,["openai/gpt-oss-120b"])
        self.assertEqual(self.usage(),{"groq":100})
        self.assertFalse(Quota(self.path).reserve("groq",100))
        print("C23 shared cap: 100 reserved; second model blocked before transport; 0 real calls")

if __name__ == "__main__":
    unittest.main(verbosity=2)
