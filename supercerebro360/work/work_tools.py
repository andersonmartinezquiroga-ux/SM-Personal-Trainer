"""Allowlisted code-generation tool. Never execute user/model supplied code."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

OPERATIONS = {'sum': ('+', '-', ((2,3,5),(-4,2,-2),(0,0,0))),
              'multiply': ('*', '+', ((2,3,6),(-4,2,-8),(0,9,0)))}


def build_calculator(folder, operation):
    if operation not in OPERATIONS:
        raise ValueError('tool operation not allowed')
    correct, wrong, examples = OPERATIONS[operation]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    def verify(path, operator):
        # Run only this exact, fixed template, never a user-supplied program.
        expected = source(operator)
        if path.read_bytes() != expected:
            raise ValueError('source integrity failure')
        result = subprocess.run([sys.executable, '-I', '-B', str(path.resolve())],
                                cwd=folder, capture_output=True, timeout=5,
                                env={'SYSTEMROOT': os.environ.get('SYSTEMROOT','')}, check=True)
        values = json.loads(result.stdout)
        return values == [c for _,_,c in examples]
    def source(operator):
        pairs = [(a,b) for a,b,_ in examples]
        return (f'import json\n\ndef calculate(a, b):\n    return a {operator} b\n\nif __name__ == "__main__":\n    print(json.dumps([calculate(a,b) for a,b in {pairs!r}]))\n').encode()
    baseline = folder / 'baseline.py'
    target = folder / 'calculator.py'
    baseline.write_bytes(source(wrong))
    if verify(baseline, wrong):
        raise RuntimeError('fault fixture did not fail')
    target.write_bytes(source(correct))
    if not verify(target, correct):
        raise RuntimeError('verification failed')
    data = target.read_bytes()
    return {'path': str(target), 'sha256': hashlib.sha256(data).hexdigest(),
            'bytes':len(data), 'checks':['baseline_failed','corrected_passed','source_integrity'],
            'cases':len(examples),'plan':['generate','test','repair','retest','deliver'],
            'worker':'work01','engine':'deterministic_allowlist'}
