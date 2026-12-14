"""Synthetic lab tests. PYTHONPATH=.. python3 -B bridge058_test.py -v"""
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from acceptance_integral_lab import serving
from bridge058 import work_status, PingLane
from integral_lab import Worker, status_api
from test_kairos_receipt_loopback import FlootFixture, DEVICE_KEY, ID


class BridgeTests(unittest.TestCase):
    def test_isolation_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Worker(Path(tmp)/'a'), Worker(Path(tmp)/'b')
            ka, kb = secrets.token_urlsafe(40), secrets.token_urlsafe(40)
            j = a.submit('offline','synthetic')
            with serving(status_api(a,ka)) as p, serving(status_api(b,kb)) as q:
                self.assertEqual(work_status(p,ka,j), 'queued')
                with self.assertRaises(PermissionError):
                    work_status(q,ka,j)
                self.assertEqual(work_status(q,kb,j),'unknown')
                self.assertEqual(a.status(j)['attempts'],0)
                a.run_once(role='04')
                self.assertEqual(work_status(p,ka,j),'complete')

    def test_bad_id_no_connection(self):
        with patch('bridge058.HTTPConnection') as conn:
            with self.assertRaises(ValueError):
                work_status(9000, secrets.token_urlsafe(40), 'invalid')
            conn.assert_not_called()

    def test_response_identity(self):
        with patch('bridge058._exchange',return_value=(200,b'{"id":"other","result":{},"jsonrpc":"2.0"}')):
            with self.assertRaisesRegex(ValueError, 'uncorrelated'):
                work_status(9000,secrets.token_urlsafe(40),'a'*64)

    def test_receipt_and_replay(self):
        fixture = FlootFixture()
        with serving(fixture.server()) as port:
            with self.assertRaises(PermissionError):
                PingLane(port,secrets.token_urlsafe(40)).poll_ack()
            self.assertEqual(fixture.polls,0)
            client = PingLane(port,DEVICE_KEY)
            ack = client.poll_ack()
            self.assertEqual(ack.status,'fixture_ack_confirmed')
            self.assertEqual(ack.command_id,ID)
            self.assertFalse(ack.physical_verified)
            self.assertEqual(client.poll_ack().status,'duplicate_confirmed')
            self.assertEqual(fixture.acks,1)

    def test_expired(self):
        fixture = FlootFixture()
        fixture.expired = True
        with serving(fixture.server()) as port:
            with self.assertRaises(ValueError):
                PingLane(port,DEVICE_KEY).poll_ack()
            self.assertEqual(fixture.acks,0)


if __name__ == '__main__':
    unittest.main()
