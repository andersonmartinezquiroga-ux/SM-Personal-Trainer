"""Synthetic lab diagnostic. Default checks local only. Use --free-cloud
only after confirming both provider projects are free and explicitly enabled
via SJM_FREE_GROQ=1 or SJM_FREE_GEMINI=1. Never logs keys or raw output.
"""
import argparse
import json
import os
import secrets
from motores_lab import LOCAL, ROUTES, PROVIDERS, answer


def diagnose(cloud=False, *, env=None, run=answer):
    env = os.environ if env is None else env
    for task, (provider, model) in [('local', ('local', LOCAL)), *ROUTES.items()]:
        row = {'model': model, 'verified': False}
        if provider != 'local':
            if not env.get(PROVIDERS[provider][1]):
                yield dict(row, state='missing_key')
                continue
            if not cloud or env.get('SJM_FREE_' + provider.upper()) != '1':
                yield dict(row, state='disabled')
                continue
        token = 'SJM-' + secrets.token_hex(6)
        result = run('Devuelve únicamente este código sin comillas: ' + token,
                     task, public=cloud, env=env)
        if result['status'] != 'ok':
            state = 'unavailable'
        elif result['model'] != model:
            state = 'fallback'
        elif result['text'].strip() != token:
            state = 'incorrect'
        else:
            state = 'passed'
        yield dict(row, state=state, verified=state == 'passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--free-cloud', action='store_true')
    rows = list(diagnose(parser.parse_args().free_cloud))
    print(json.dumps(rows, indent=2))
    raise SystemExit(0 if all(r['verified'] for r in rows) else 1)
