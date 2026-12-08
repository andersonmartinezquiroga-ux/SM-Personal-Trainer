"""Untrusted local-model mission proposals, reviewed before persistent scheduling."""
import hashlib
import json
import re
import time
from missions import Missions, canonical, validate_steps
from bound_inputs import bundle_inputs, bind_plan, explicit_stage_count
from model_planner import validate
from probe_local import request


def parse_plan(raw):
    if not isinstance(raw, str) or len(raw) > 16000:
        raise ValueError('invalid response')
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError('duplicate field')
            out[k] = v
        return out
    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != {'steps'}:
        raise ValueError('invalid plan')
    steps = obj['steps']
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise ValueError('invalid step count')
    # Research sources must be supplied by the operator, never invented by a model.
    for step in steps:
        validate(canonical(step))
    return steps


def requested_literals(text):
    """Conservative check of explicitly quoted Spanish title/description values."""
    fields = {'title':r'\btitulad[oa]\s+"([^"\r\n]+)"',
              'description':r'\bdescripci[oó]n\s+"([^"\r\n]+)"'}
    return [(key,value) for key,pattern in fields.items()
            for value in re.findall(pattern,text,re.I)]


def preserves_literals(raw, literals):
    if not literals:
        return True
    try:
        steps = parse_plan(raw)
    except (ValueError,TypeError):
        return False
    return all(any(step.get('tool') == 'static_page' and step.get(key) == value
                   for step in steps) for key,value in literals)


def local_proposer(model, *, send=request):
    if not isinstance(model, str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?', model, re.I) or 'cloud' in model.lower():
        raise ValueError('local Qwen required')
    def propose(text):
        catalog = send('/api/tags')
        if model not in {m.get('name') for m in catalog['models']}:
            raise RuntimeError('model not installed')
        literals = requested_literals(text)
        system = 'Return JSON {"steps":[...]} only. Up to 8 steps. Allowed: {"tool":"calculator","operation":"sum" or "multiply"} or {"tool":"static_page","title":"...","description":"..."}. Unsupported requests: {"steps":[]}. Do not invent sources, run commands or claim work completed. Copy explicitly quoted titles and descriptions character for character, including every digit and punctuation mark.'
        for attempt in range(2):
            messages = [{'role':'system','content':system},{'role':'user','content':text}]
            if attempt:
                messages[0]['content'] += ' Your previous response did not preserve the quoted text. Check each character against the original user instruction before returning the JSON. Do not change the requested order or invent steps.'
            result = send('/api/chat', {'model':model,'stream':False,'format':'json','think':False,
                'options':{'temperature':0,'num_predict':2048}, 'messages':messages})
            if result.get('done') is not True or result.get('done_reason','stop') != 'stop':
                raise RuntimeError('incomplete response')
            raw = result['message']['content']
            if preserves_literals(raw,literals):
                return raw
        # Never silently repair or approve a mismatched plan.
        return '{"steps":[]}'
    return propose


class MissionPlanner:
    def __init__(self, worker, propose, bound_propose=None):
        self.worker, self.propose = worker, propose
        self.bound_propose = bound_propose
        self.missions = Missions(worker)
        with worker.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS mission_proposals (id TEXT PRIMARY KEY, instruction TEXT NOT NULL, steps TEXT, status TEXT NOT NULL, mission_id TEXT, updated REAL NOT NULL)')
    def submit(self, text):
        if not isinstance(text,str) or not 1 <= len(text.strip()) <= 3300 or len(text)>3300:
            raise ValueError('invalid instruction')
        ident = hashlib.sha256(text.strip().encode()).hexdigest()
        return self._submit(text,ident,lambda:self.propose(text),parse_plan)
    def submit_bound(self,text,csv,query,sources):
        if not isinstance(text,str) or not 1<=len(text.strip())<=3300 or len(text)>3300:
            raise ValueError("invalid instruction")
        bundle=bundle_inputs(csv,query,sources)
        ident=hashlib.sha256(("bound:"+canonical({"instruction":text.strip(),"bundle":bundle})).encode()).hexdigest()
        if self.bound_propose is None:
            return {"id":ident,"status":"runtime_unavailable","steps":None,"mission_id":None}
        def parse(raw):
            steps=bind_plan(raw,bundle,explicit_stage_count(text))
            for key,value in requested_literals(text):
                if not any(s.get("tool")=="static_page" and s.get(key)==value for s in steps):
                    raise ValueError("quoted text mismatch")
            return steps
        return self._submit(text,ident,lambda:self.bound_propose(text,tuple(bundle)),parse)
    def _submit(self,text,ident,generate,parse):
        if self.status(ident) is not None:
            return self.status(ident)
        try:
            raw = generate()
        except Exception:
            # A temporary runtime failure is not persisted as a final decision.
            return {'id':ident,'status':'runtime_unavailable','steps':None,'mission_id':None}
        try:
            payload = canonical(parse(raw)); status = 'awaiting_approval'
        except (ValueError,TypeError):
            payload = None; status = 'blocked'
        with self.worker.tx() as db:
            db.execute('INSERT OR IGNORE INTO mission_proposals VALUES (?,?,?,?,?,?)',(ident,text,payload,status,None,time.time()))
        return self.status(ident)
    def status(self, ident):
        with self.worker.tx() as db:
            row=db.execute('SELECT steps,status,mission_id FROM mission_proposals WHERE id=?',(ident,)).fetchone()
        return None if row is None else {'id':ident,'steps':json.loads(row[0]) if row[0] else None,'status':row[1],'mission_id':row[2]}
    def decide(self, ident, approve):
        if type(approve) is not bool:
            raise ValueError('explicit decision required')
        with self.worker.tx() as db:
            row=db.execute('SELECT steps,status FROM mission_proposals WHERE id=?',(ident,)).fetchone()
            if not row or row[1]!='awaiting_approval':
                return False
            mid=None
            if approve:
                steps=json.loads(row[0]);validate_steps(steps)
                payload=canonical(steps)
                mid=hashlib.sha256(payload.encode()).hexdigest()
                db.execute('INSERT OR IGNORE INTO missions(id,steps,status,updated) VALUES (?,?,?,?)',(mid,payload,'active',time.time()))
            db.execute('UPDATE mission_proposals SET status=?,mission_id=?,updated=? WHERE id=?',('approved' if approve else 'rejected',mid,time.time(),ident))
        return True
