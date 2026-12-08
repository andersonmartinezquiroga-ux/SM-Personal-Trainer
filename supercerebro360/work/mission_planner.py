"""Untrusted local-model mission proposals, reviewed before persistent scheduling."""
import hashlib
import json
import re
import time
from missions import Missions, canonical, validate_steps
from bound_inputs import bundle_inputs, bind_plan, explicit_stage_count
from model_planner import validate
from probe_local import request
from specialists import allowed, validate_role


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
    def specialist(text, tools):
        options = []
        fields = {'calculator': {'operation': {'type':'string','enum':['sum','multiply']}},
                  'static_page': {'title': {'type':'string'}, 'description': {'type':'string'}}}
        for tool in tools:
            if tool not in fields: continue
            props={'tool':{'type':'string','enum':[tool]},**fields[tool]}
            options.append({'type':'object','properties':props,'required':list(props),'additionalProperties':False})
        if not options: raise ValueError('no available tools')
        if model not in {m.get('name') for m in send('/api/tags')['models']}:
            raise RuntimeError('model not installed')
        count=explicit_stage_count(text)
        schema={'type':'object','properties':{'steps':{'type':'array','items':{'anyOf':options},'maxItems':count or 8}},'required':['steps'],'additionalProperties':False}
        system='Return JSON with key steps. Use only the allowed tools. Calculator operation sum means addition; multiply means multiplication. Copy quoted title and description exactly. Unsupported requests: {"steps":[]}. Do not add unrequested steps.'
        examples={'calculator':'{"tool":"calculator","operation":"sum"} or {"tool":"calculator","operation":"multiply"}', 'static_page':'{"tool":"static_page","title":"...","description":"..."}'}
        system+=' Allowed step formats: '+ '; '.join(examples[t] for t in tools if t in examples)+'. Preserve the requested order.'
        if count is not None: system+=f' For supported requests return exactly {count} steps.'
        # A single-stage grammar and a multi-stage JSON proposal have different
        # failure modes. Try the alternative once; validate both identically.
        formats=['json',schema] if count and count>1 else [schema,'json']
        for attempt,fmt in enumerate(formats):
            messages=[{'role':'system','content':system+(' Check every tool, stage count, order and quoted value; the previous response was invalid.' if attempt else '')},{'role':'user','content':text}]
            result=send('/api/chat',{'model':model,'stream':False,'format':fmt,'think':False,'options':{'temperature':0,'num_predict':2048},'messages':messages})
            if result.get('done') is not True or result.get('done_reason','stop')!='stop': raise RuntimeError('incomplete response')
            raw=result['message']['content']
            try:
                steps=parse_plan(raw)
                if any(step['tool'] not in tools for step in steps): continue
                if count is not None and len(steps)!=count: continue
                if preserves_literals(raw,requested_literals(text)): return raw
            except (ValueError,TypeError): pass
        return '{"steps":[]}'
    propose.specialist = specialist
    return propose


class MissionPlanner:
    def __init__(self, worker, propose, bound_propose=None):
        self.worker, self.propose = worker, propose
        self.bound_propose = bound_propose
        self.missions = Missions(worker)
        with worker.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS mission_proposals (id TEXT PRIMARY KEY, instruction TEXT NOT NULL, steps TEXT, status TEXT NOT NULL, mission_id TEXT, updated REAL NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS specialist_assignments (proposal_id TEXT PRIMARY KEY, role TEXT NOT NULL)')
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
    def submit_specialist(self,role,text,csv='',query='',sources=None):
        tools=allowed(role)
        if not isinstance(text,str) or not 1<=len(text.strip())<=3300 or len(text)>3300:
            raise ValueError('invalid instruction')
        sources=[] if sources is None else sources
        bundle=bundle_inputs(csv,query,sources) if csv or query or sources else {}
        if any(tool not in tools for tool in bundle):
            raise ValueError('input outside assigned role')
        if not bundle and not set(tools)&{'static_page','calculator'}:
            raise ValueError('role requires supplied inputs')
        ident=hashlib.sha256(('role:'+canonical({'role':role,'instruction':text.strip(),'bundle':bundle})).encode()).hexdigest()
        prompt=text+'\nHerramientas permitidas para este encargo: '+', '.join(tools)+'. No uses otras herramientas.'
        def generate():
            if bundle:
                if self.bound_propose is None: raise RuntimeError('bound planner unavailable')
                return self.bound_propose(prompt,tuple(bundle))
            restricted=getattr(self.propose,'specialist',None)
            return restricted(text,tools) if restricted else self.propose(prompt)
        def parse(raw):
            steps=bind_plan(raw,bundle,explicit_stage_count(text)) if bundle else parse_plan(raw)
            validate_role(role,steps)
            count=explicit_stage_count(text)
            if count is not None and count!=len(steps): raise ValueError('stage count mismatch')
            for key,value in requested_literals(text):
                if not any(s.get('tool')=='static_page' and s.get(key)==value for s in steps):
                    raise ValueError('quoted text mismatch')
            return steps
        return self._submit(text,ident,generate,parse,role=role)
    def _submit(self,text,ident,generate,parse,role=None):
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
            if role is not None:
                db.execute('INSERT OR IGNORE INTO specialist_assignments VALUES (?,?)',(ident,role))
        return self.status(ident)
    def status(self, ident):
        with self.worker.tx() as db:
            row=db.execute('SELECT steps,status,mission_id FROM mission_proposals WHERE id=?',(ident,)).fetchone()
            role=db.execute('SELECT role FROM specialist_assignments WHERE proposal_id=?',(ident,)).fetchone()
        if row is None: return None
        result={'id':ident,'steps':json.loads(row[0]) if row[0] else None,'status':row[1],'mission_id':row[2]}
        if role: result['role']=role[0]
        return result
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
                role=db.execute('SELECT role FROM specialist_assignments WHERE proposal_id=?',(ident,)).fetchone()
                if role: validate_role(role[0],steps)
                payload=canonical(steps)
                mid=hashlib.sha256(payload.encode()).hexdigest()
                db.execute('INSERT OR IGNORE INTO missions(id,steps,status,updated) VALUES (?,?,?,?)',(mid,payload,'active',time.time()))
            db.execute('UPDATE mission_proposals SET status=?,mission_id=?,updated=? WHERE id=?',('approved' if approve else 'rejected',mid,time.time(),ident))
        return True
