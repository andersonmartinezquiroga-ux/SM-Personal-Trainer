"""Offline regression for concurrent clicks and rollback during WORK01.
Run python3 -B delivery-contention-test.py. Only temporary lab queues are used.
"""
import json
import runpy
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

Lab = runpy.run_path(str(Path(__file__).with_name('delivery-acceptance.py')))['Lab']


def race(interrupt):
    with tempfile.TemporaryDirectory() as root:
        clients = [Lab(root), Lab(root)]
        try:
            assert [c.call('read') for c in clients] == ['ready', 'ready']
            barrier = Barrier(2, timeout=5)

            def click(client):
                barrier.wait()
                return client.call('click')

            with ThreadPoolExecutor(2) as pool:
                replies = list(pool.map(click, clients))
            assert set(replies) <= {'queued', 'readback_required'}
            assert 'queued' in replies
            states = [c.call('read') for c in clients]
            assert sorted(states) == ['readback_required', 'running']
            owner = clients[states.index('running')]
            observer = clients[states.index('readback_required')]
            number, result, proof = owner.row()
            assert proof is None
            ticket = json.loads(result)
            assert ticket['dispatch_state'] == 'local_running'
            assert observer.call('rollback') == 'readback_required'
            assert (Path(root) / 'admission-disabled').is_file()
            assert observer.call('click') == 'readback_required'
            assert observer.row() == (number, result, proof)
            if interrupt:
                owner.close()
                clients.remove(owner)
                assert observer.call('read') == 'readback_required'
            else:
                assert owner.call('finish') == 'verified'
                assert observer.call('read') == 'verified'
        finally:
            for client in clients:
                client.close()

        reopened = Lab(root)
        try:
            expected = 'readback_required' if interrupt else 'verified'
            assert reopened.call('read') == reopened.call('click') == expected
            new_number, result, proof = reopened.row()
            assert number == new_number
            for key in ('dispatch_attempt', 'job'):
                assert json.loads(result)[key] == ticket[key]
            files = list(Path(root).rglob('documento.txt'))
            if interrupt:
                assert not files and proof is None
            else:
                assert len(files) == 1
                assert json.loads(proof)['attempt'] == ticket['dispatch_attempt']
        finally:
            reopened.close()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    for interrupted in (False, True):
        race(interrupted)
        print('PASS concurrent click, admission stop, restart, interrupted =', interrupted)
