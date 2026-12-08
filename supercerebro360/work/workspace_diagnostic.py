"""Bounded, read-only diagnosis of WORK evidence, never repairs or accesses other roots."""
import hashlib
import json
import re
from pathlib import Path
from deliverables import read_verified
from health import snapshot


def validate_id(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-f0-9]{32}',value):
        raise ValueError('invalid diagnostic id')


def build_report(worker,folder,check_id):
    validate_id(check_id)
    with worker.tx() as db:
        total=db.execute("SELECT count(*) FROM jobs WHERE status='complete'").fetchone()[0]
        ids=[r[0] for r in db.execute("SELECT id FROM jobs WHERE status='complete' ORDER BY updated DESC,id LIMIT 100")]
    issues=[]
    for ident in ids:
        try: ok=read_verified(worker,ident) is not None
        except (OSError,ValueError,TypeError,AttributeError): ok=False
        if not ok: issues.append(ident)
    health=snapshot(worker)
    report={'check_id':check_id,'scope':'local_workspace_read_only','completed_total':total,'checked':len(ids),'unchecked':max(0,total-len(ids)),'verified':len(ids)-len(issues),'invalid_job_ids':issues,'scheduler':health['scheduler'],'jobs':health['jobs'],'missions':health['missions'],'repair_performed':False,'external_verification':False,'finding':'issues_found' if issues else 'sample_verified' if ids else 'no_completed_artifacts'}
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(report,ensure_ascii=False,indent=2).encode()
    target=folder/'diagnostic.json';target.write_bytes(raw)
    if target.read_bytes()!=raw:raise RuntimeError('diagnostic write verification failed')
    return {'path':str(target),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'checks':['bounded_artifact_hashes','report_readback'],'worker':'work06','engine':'local_diagnostic'}
