"""Owner-authorized isolated acceptance report. Never installs, downloads or changes startup."""
import argparse
import json
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from probe_local import request
from acceptance_local_chat import evaluate as chat_evaluate
from acceptance_lifecycle import evaluate as lifecycle_evaluate

MODEL = 'qwen3:4b'


def verify(root, *, catalog=request, chat=chat_evaluate, lifecycle=lifecycle_evaluate):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    lab = Path(tempfile.mkdtemp(prefix='equipo-', dir=root))
    report = {'version':'040','date_utc':datetime.now(timezone.utc).isoformat(),
              'platform':sys.platform,'model':MODEL,'passed':False,
              'scope':'synthetic local acceptance; not continuous availability',
              'checks':[]}
    def record(name, passed, reason):
        report['checks'].append({'check':name,'passed':passed,'reason':reason})
    def finish():
        report['passed'] = len(report['checks']) == 3 and all(x['passed'] for x in report['checks'])
        (lab/'resultado_equipo.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        return report, lab/'resultado_equipo.json'
    try:
        installed = MODEL in {x['name'] for x in catalog('/api/tags')['models']}
    except Exception:
        record('runtime',False,'runtime_unavailable')
        return finish()
    record('runtime',installed,'installed' if installed else 'model_missing')
    if not installed:
        return finish()
    try:
        result=chat(MODEL)
        ok=result.get('passed') is True and result.get('mode')=='real_local_chat'
        record('conversation',ok,'verified' if ok else 'acceptance_failed')
        # Synthetic questions only; no raw model reasoning or runtime logs exported.
        report['conversation_cases']=[{'case':x['case'],'passed':x['passed'] is True} for x in result.get('results',[])]
    except Exception as exc:
        record('conversation',False,type(exc).__name__)
    # Never approve a real order; only the exact synthetic plans in lifecycle_evaluate.
    try:
        result=lifecycle(lab,MODEL,manual=False)
        ok=result.get('passed') is True and result.get('mode')=='real_model'
        record('continuity',ok,'verified' if ok else 'acceptance_failed')
        if ok:
            report['continuity_checks']=result['checks']
            report['artifact_hashes']=[{'name':x['name'],'sha256':x['sha256']} for x in result['artifacts']]
    except Exception as exc:
        record('continuity',False,type(exc).__name__)
    return finish()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent/'pruebas_equipo')
    p.add_argument('--autorizar-prueba',action='store_true',required=True)
    a=p.parse_args()
    report,path=verify(a.root)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print('Informe para compartir: '+str(path))
    raise SystemExit(0 if report['passed'] else 2)
