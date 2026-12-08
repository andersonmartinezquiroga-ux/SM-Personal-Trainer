"""Bounded research submission and verified downloads for the local WORK panel."""
import hashlib
import re
from pathlib import Path


def deliver(worker, job):
    if not isinstance(job, str) or not re.fullmatch(r'[a-f0-9]{64}', job):
        raise ValueError('invalid job id')
    state = worker.status(job)
    if not state or state.get('status') != 'complete':
        raise ValueError('job not complete')
    evidence = state.get('evidence') or {}
    names = {'index.html', 'calculator.py', 'research.json'}
    relative = Path(evidence['path'])
    if relative.parts != ('deliverables', job, str(state['attempts']), relative.name) or relative.name not in names:
        raise ValueError('invalid deliverable path')
    root = worker.root.resolve()
    target = root / relative
    if target.resolve() != target or not target.is_file():
        raise ValueError('invalid file')
    with target.open('rb') as f:
        raw = f.read(1_000_001)
    if len(raw) > 1_000_000 or len(raw) != evidence['bytes'] or hashlib.sha256(raw).hexdigest() != evidence['sha256']:
        raise ValueError('deliverable integrity failed')
    return relative.name, raw
