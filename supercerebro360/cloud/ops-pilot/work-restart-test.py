"""Regression tests for unknown admission and rollback without a browser."""
import json
import runpy
import tempfile
from pathlib import Path

Lab=runpy.run_path(str(Path(__file__).with_name('delivery-acceptance.py')))['Lab']
if not __debug__:raise SystemExit(2)
for flag,expected in [('--missing','readback_required'),('--abort-reservation','queued')]:
    with tempfile.TemporaryDirectory() as root:
        lab=Lab(root,'--automatic',flag)
        try:
            assert lab.call('click')=='readback_required'
            saved=lab.row()
            if flag=='--missing':
                assert json.loads(saved[1])['dispatch_state']=='native_admission_unknown'
                assert (Path(root)/'single-attempt.json').exists()
            else:
                assert saved[1:]==(None,None)
                assert not (Path(root)/'single-attempt.json').exists()
        finally:lab.close()
        lab=Lab(root,'--automatic')
        try:
            assert lab.call('read')==lab.call('click')==expected
            assert saved==lab.row() and not (Path(root)/'deliverables').exists()
        finally:lab.close()
        print('PASS',flag,'reopen without resend')
with tempfile.TemporaryDirectory() as root:
    lab=Lab(root,'--automatic')
    try:
        assert lab.call('click')=='queued'
        assert lab.call('read')=='verified'
        saved=lab.row()
        assert lab.call('fault')==lab.call('click')=='readback_required'
        assert lab.call('restore')=='verified'
        assert saved==lab.row()
    finally:lab.close()
    print('PASS readback failure and restore, no new attempt')
