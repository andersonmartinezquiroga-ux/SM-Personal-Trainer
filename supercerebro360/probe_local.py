"""Check an already installed Ollama model; no pulls, cloud requests, or secrets."""
import argparse
import json
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

BASE = 'http://127.0.0.1:11434'

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(BASE + path, data=data, headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=60 if data else 3) as r:
        return json.loads(r.read(2_000_000))

def readiness(model, send=request):
    """Read only the configured local catalog; never imply inference is healthy."""
    if (not isinstance(model, str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?', model, re.I)
            or 'cloud' in model.lower()):
        raise ValueError('Only local Qwen names are accepted')
    state = 'runtime_unavailable'
    try:
        catalog = send('/api/tags')
    except HTTPError:
        state = 'catalog_request_failed'
    except OSError:
        pass
    except (ValueError, TypeError):
        state = 'invalid_catalog'
    else:
        models = catalog.get('models') if isinstance(catalog, dict) else None
        if (not isinstance(models, list) or not all(isinstance(item, dict)
                and isinstance(item.get('name'), str) and item['name']
                for item in models)):
            state = 'invalid_catalog'
        else:
            state = ('model_listed' if any(item['name'] == model for item in models)
                     else 'model_missing')
    return {'state': state, 'model': model, 'inference_verified': False,
            'manual_tools_available_without_model': True}


def probe(model, send=request, clock=time.monotonic):
    if not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?', model, re.I) or 'cloud' in model.lower():
        raise ValueError('Only local Qwen names are accepted')
    report = {'model':model,'runtime':'unavailable','installed':False,'inference':False,'quality_pass':False,'ms':None,'mode':'local_endpoint_probe'}
    try:
        catalog = send('/api/tags')
        names = {x.get('name') for x in catalog['models']}
    except Exception:
        return report
    report['runtime'] = 'reachable'
    if model not in names:
        return report
    report['installed'] = True
    start = clock()
    try:
        result = send('/api/chat', {'model':model,'messages':[{'role':'user','content':'Cuánto es 17 por 6? Responde solo con el número.'}],'stream':False,'options':{'temperature':0,'num_predict':32}})
        text = result['message']['content'].strip()
        report['inference'] = bool(text) and result.get('done') is True
        report['quality_pass'] = report['inference'] and text.rstrip('.!') == '102'
    except Exception:
        pass
    report['ms'] = round((clock()-start)*1000)
    return report

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', default='qwen3:0.6b')
    args = p.parse_args()
    print(json.dumps(probe(args.model), ensure_ascii=False, indent=2))
