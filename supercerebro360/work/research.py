"""Offline evidence search over operator-supplied text. No network or model calls."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path


def tokens(text):
    folded = unicodedata.normalize('NFKD', text.casefold())
    return set(re.findall(r'\w{3,}', ''.join(c for c in folded if not unicodedata.combining(c))))


def validate(query, sources):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200 or not tokens(query):
        raise ValueError('invalid query')
    if not isinstance(sources, list) or not 1 <= len(sources) <= 6:
        raise ValueError('invalid sources')
    seen = set()
    for source in sources:
        if not isinstance(source, dict) or set(source) != {'id','text'}:
            raise ValueError('invalid source fields')
        name, text = source['id'], source['text']
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', name) or name in seen:
            raise ValueError('invalid or duplicate source id')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 10000 or len(text) > 10000:
            raise ValueError('invalid source text')
        seen.add(name)


def build_report(folder, query, sources):
    validate(query, sources)
    keys = tokens(query)
    manifest, matches = [], []
    for source in sources:
        text = source['text']
        digest = hashlib.sha256(text.encode()).hexdigest()
        manifest.append({'id':source['id'],'sha256':digest,'origin':'operator_supplied_unverified'})
        for number, line in enumerate(text.splitlines(), 1):
            excerpt = line.strip()[:350]
            score = len(keys & tokens(excerpt))
            if score:
                matches.append({'source':source['id'],'line':number,'excerpt':excerpt,'score':score})
    matches.sort(key=lambda m: (-m['score'],m['source'],m['line']))
    report = {'query':query,'method':'lexical_offline','external_verification':False,
              'sources':manifest,'matches':matches[:12], 'finding':'matches_found' if matches else 'no_matches'}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder/'research.json'
    data = json.dumps(report,ensure_ascii=False,indent=2).encode()
    target.write_bytes(data)
    actual = target.read_bytes()
    if actual != data or json.loads(actual) != report:
        raise RuntimeError('report verification failed')
    return {'path':str(target),'sha256':hashlib.sha256(actual).hexdigest(),'bytes':len(actual),
            'checks':['source_hashes','exact_excerpts','report_readback'],'matches':len(report['matches']),
            'external_verification':False,'worker':'work01','engine':'lexical_offline'}
