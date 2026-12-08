"""Offline owner-operated backup and restore of verified WORK data (trusted local storage)."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from contextlib import closing
from work01 import Worker
from execution_lock import execution_lock
from deliverables import read_verified, NAMES

MAX_FILES = 2001
MAX_BYTES = 100_000_000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def completed(db):
    return db.execute("SELECT id FROM jobs WHERE status='complete' ORDER BY id").fetchall()


def backup(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    if root in output.parents or output == root or output.exists():
        raise ValueError('choose a new archive outside the work root')
    if not (root/'work.sqlite').is_file():
        raise ValueError('existing workspace required')
    w = Worker(root)
    with execution_lock(root), tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp)/'work.sqlite'
        # Owner must stop all WORK processes before backup. BEGIN IMMEDIATE blocks
        # cooperative DB writers while copying evidence and a consistent DB snapshot.
        with w.tx() as db:
            ids = completed(db)
            if len(ids) >= MAX_FILES:
                raise ValueError('too many artifacts')
            if db.execute("SELECT 1 FROM jobs WHERE status='running' LIMIT 1").fetchone():
                raise ValueError('running jobs; recover before backup')
            with closing(sqlite3.connect(w.db)) as source, closing(sqlite3.connect(copy)) as dest:
                source.backup(dest)
            rows = db.execute("SELECT id,attempts,evidence FROM jobs WHERE status='complete' ORDER BY id").fetchall()
            total = copy.stat().st_size
            if total > MAX_BYTES: raise ValueError('backup too large')
            contents = {'work.sqlite':copy.read_bytes()}
            for ident, attempt, encoded in rows:
                if not re.fullmatch(r'[0-9a-f]{64}',ident):
                    raise ValueError('invalid job id')
                evidence = json.loads(encoded)
                portable = evidence['path'].replace('\\', '/')
                name = portable.rsplit('/',1)[-1]
                rel = f'deliverables/{ident}/{attempt}/{name}'
                target = root/rel
                if name not in NAMES or target.resolve()!=target or portable!=rel or attempt not in (1,2,3):
                    raise ValueError('invalid evidence path')
                with target.open('rb') as f:
                    raw = f.read(1_000_001)
                if len(raw)>1_000_000 or len(raw)!=evidence['bytes'] or digest(raw)!=evidence['sha256']:
                    raise ValueError('artifact not verified')
                total += len(raw)
                if total > MAX_BYTES: raise ValueError('backup too large')
                contents[rel]=raw
        manifest = {'format':1,'files':{k:{'bytes':len(v),'sha256':digest(v)} for k,v in contents.items()}}
        # Exclusive creation: never overwrite an earlier backup.
        with output.open('xb') as stream:
            try:
                with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
                    z.writestr('manifest.json',json.dumps(manifest,sort_keys=True))
                    for k,v in contents.items(): z.writestr(k,v)
            except Exception:
                stream.close(); output.unlink(); raise
    return {'files':len(contents),'completed_jobs':len(rows),'archive':str(output)}


def restore(archive, destination):
    dest = Path(destination).resolve()
    if dest.exists(): raise ValueError('restore into a new directory only')
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist(); names=[i.filename for i in infos]
        if len(names)!=len(set(names)) or len(names)>MAX_FILES+1 or sum(i.file_size for i in infos)>MAX_BYTES+1_000_000:
            raise ValueError('invalid archive size or duplicate name')
        manifest=json.loads(z.read('manifest.json'))
        files=manifest['files']
        if manifest['format']!=1 or set(names)!=set(files)|{'manifest.json'} or 'work.sqlite' not in files:
            raise ValueError('invalid manifest')
        # Stage privately and validate before creating final destination.
        with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
            root=Path(staging)/'data';root.mkdir()
            for name, meta in files.items():
                if name!='work.sqlite' and not re.fullmatch(r'deliverables/[0-9a-f]{64}/[1-3]/(?:index\.html|calculator\.py|research\.json|data_report\.json|diagnostic\.json)',name):
                    raise ValueError('invalid archive member')
                raw=z.read(name)
                if len(raw)!=meta['bytes'] or digest(raw)!=meta['sha256']:
                    raise ValueError('archive integrity failure')
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            with closing(sqlite3.connect(root/'work.sqlite')) as db:
                if db.execute('PRAGMA integrity_check').fetchone()!=('ok',): raise ValueError('invalid database')
                ids=completed(db)
                if db.execute("SELECT 1 FROM jobs WHERE status='running' LIMIT 1").fetchone(): raise ValueError('running jobs')
                # Remove historical heartbeat; restored workspace has no live service.
                db.execute('DROP TABLE IF EXISTS scheduler_health');db.commit()
            w=Worker(root)
            for (ident,) in ids:
                if read_verified(w,ident) is None: raise ValueError('unverified restored artifact')
            if dest.exists(): raise ValueError('destination already exists')
            os.rename(root,dest)
    return {'restored':str(dest),'completed_jobs':len(ids),'files':len(files)}


def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='action',required=True)
    b=s.add_parser('backup');b.add_argument('root');b.add_argument('archive');b.add_argument('--procesos-detenidos',required=True,action='store_true')
    r=s.add_parser('restore');r.add_argument('archive');r.add_argument('destination')
    a=p.parse_args();result=backup(a.root,a.archive) if a.action=='backup' else restore(a.archive,a.destination)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
