"""Read only verified completed work artifacts from the trusted local root."""
import hashlib
import re
from pathlib import Path

NAMES = {'index.html', 'calculator.py', 'research.json','data_report.json','diagnostic.json', 'documento.txt'}


def read_verified(worker, job):
    if not isinstance(job, str) or not re.fullmatch(r'[0-9a-f]{64}', job):
        raise ValueError('invalid job id')
    state = worker.status(job)
    if not state or state['status'] != 'complete':
        return None
    evidence = state.get('evidence') or {}
    portable = evidence.get('path', '').replace('\\', '/')
    name = portable.rsplit('/', 1)[-1]
    if name not in NAMES:
        return None
    root = Path(worker.root).resolve()
    expected = root / 'deliverables' / job / str(state['attempts']) / name
    if expected.resolve() != expected or portable != expected.relative_to(root).as_posix():
        return None
    with expected.open('rb') as f:
        data = f.read(1000001)
    if len(data) > 1000000 or len(data) != evidence.get('bytes') or hashlib.sha256(data).hexdigest() != evidence.get('sha256'):
        return None
    return name, data
