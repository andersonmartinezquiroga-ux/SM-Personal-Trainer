"""Offline launcher acceptance with isolated home and actual WORK01."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

def check():
    with tempfile.TemporaryDirectory() as home:
        def run(action,expected,code=0):
            p=subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('work-console.py')),action],
                env={**os.environ,'HOME':home},capture_output=True,text=True,timeout=15)
            assert p.returncode==code and expected in p.stdout,(action,p.returncode,p.stdout,p.stderr)
            assert home not in p.stdout and 'deliverables' not in p.stdout
        run('consultar','Listo')
        run('iniciar','integridad verificada')
        root=Path(home)/'.sjm-work01-lab'
        def row():
            with sqlite3.connect(root/'queue.db') as db:
                rows=db.execute('SELECT id,result,evidence FROM command_jobs').fetchall()
            assert len(rows)==1
            return rows[0]
        original=row()
        proof=json.loads(original[2])
        path,=root.glob('deliverables/*/*/documento.txt')
        data=path.read_bytes()
        assert hashlib.sha256(data).hexdigest()==proof['sha256']
        assert data=='Operaciones\n\nPrueba local de entrega.\n'.encode()
        run('iniciar','integridad verificada')
        assert row()==original
        path.write_bytes(b'x'*len(data))
        run('consultar','sin confirmar',2)
        path.write_bytes(data)
        run('consultar','integridad verificada')
        marker=root/'single-attempt.json'
        raw=marker.read_bytes()
        marker.write_text('{}')
        run('iniciar','sin confirmar',2)
        marker.write_bytes(raw)
        assert row()==original
        with sqlite3.connect(root/'queue.db') as db:
            db.execute('DELETE FROM command_jobs')
        run('iniciar','sin confirmar',2)
        with sqlite3.connect(root/'queue.db') as db:
            assert db.execute('SELECT count(*) FROM command_jobs').fetchone()==(0,)
        assert list(root.rglob('documento.txt'))==[path] and marker.read_bytes()==raw
        print('PASS automatic local completion, restart, altered file, mismatched witness, lost queue, no resend')
    with tempfile.TemporaryDirectory() as home:
        run('detener','Ingreso cerrado')
        run('iniciar','deshabilitado')
        assert not list(Path(home).rglob('documento.txt'))
        print('PASS persistent stop before admission')

if __name__=='__main__':
    if not __debug__: raise SystemExit(2)
    check()
