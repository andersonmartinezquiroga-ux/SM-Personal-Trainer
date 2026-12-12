"""Aux 05: real process exit during SQLite mission writes; no model needed."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from deliverables import read_verified
from missions import Missions
from work01 import Worker


HERE = Path(__file__).resolve().parent
CRASH = """
import os
import sys
from pathlib import Path
from missions import Missions
from work01 import Worker

class Interrupted(Missions):
    def _record_event(self, db, event, **kwargs):
        result = super()._record_event(db, event, **kwargs)
        if event == sys.argv[3]:
            os._exit(23)
        return result

Interrupted(Worker(Path(sys.argv[1]))).advance(sys.argv[2])
"""


class AtomicMissionRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sc360-atomic-tested-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.worker = Worker(self.root)
        self.missions = Missions(self.worker)
        self.mid = self.missions.submit(
            [{'tool':'calculator','operation':'multiply'}], approved=True
        )

    def interrupted(self, event):
        child = subprocess.run(
            [sys.executable, '-c', CRASH, str(self.root), self.mid, event],
            cwd=HERE, capture_output=True, timeout=10
        )
        self.assertEqual(child.returncode, 23, child.stderr.decode())
        self.worker = Worker(self.root)
        self.missions = Missions(self.worker)

    def event_count(self, label):
        return sum(item['event'] == label for item in self.missions.events(self.mid))

    def test_process_exit_during_enqueue_leaves_no_orphan_job(self):
        self.interrupted('step_queued')
        self.assertIsNone(self.missions.status(self.mid)['steps'][0]['execution'])
        self.assertEqual(self.event_count('step_queued'), 0)
        self.assertEqual(self.missions.tick(self.mid)['status'], 'complete')
        self.assertEqual(self.event_count('step_queued'), 1)
        self.assertEqual(self.event_count('mission_completed'), 1)

    def test_process_exit_during_close_keeps_artifact_and_replays_only_audit(self):
        staged = self.missions.advance(self.mid)
        job = staged['steps'][0]['job_id']
        self.assertEqual(self.worker.run_once(), job)
        artifact = read_verified(self.worker, job)
        self.assertIsNotNone(artifact)
        ev = self.worker.status(job)['evidence']
        artifact_path = self.root / ev['path']
        before = artifact_path.stat()
        self.interrupted('mission_completed')
        state = self.missions.status(self.mid)
        self.assertEqual((state['status'], state['verified_steps']), ('active', 0))
        self.assertEqual(self.event_count('step_verified'), 0)
        self.assertEqual(self.event_count('mission_completed'), 0)
        for _ in range(3):
            final = self.missions.tick(self.mid)
        self.assertEqual((final['status'], final['verified_steps']), ('complete', 1))
        self.assertEqual(self.event_count('step_verified'), 1)
        self.assertEqual(self.event_count('mission_completed'), 1)
        self.assertEqual(self.worker.status(job)['attempts'], 1)
        self.assertEqual(read_verified(self.worker, job), artifact)
        self.assertEqual(artifact_path.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(len(list((self.root/'deliverables'/job).glob('*/calculator.py'))), 1)


if __name__ == '__main__':
    unittest.main()
