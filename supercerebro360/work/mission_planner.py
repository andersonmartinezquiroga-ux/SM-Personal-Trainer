"""Untrusted local-model mission proposals, reviewed before persistent scheduling."""
import hashlib
import json
import re
import time
from missions import Missions, canonical, validate_steps, ROLE_BY_TOOL
from bound_inputs import bundle_inputs, bind_plan, explicit_stage_count, requested_literals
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


def preserves_literals(raw, literals):
    if not literals:
        return True
    try:
        steps = parse_plan(raw)
    except (ValueError,TypeError):
        return False
    return all(any(step.get('tool') == 'static_page' and step.get(key) == value
                   for step in steps) for key,value in literals)


def explicit_calculator_intent(text):
    """Recognize only a simple, affirmative, single-stage calculator order."""
    match = re.fullmatch(
        r'\s*(?:(?:exactamente\s+)?(?:una|1)\s+(?:sola\s+)?etapa\s*:\s*)?'
        r'(?:crea|genera|haz|construye|prepara|desarrolla)\s+(?:una\s+)?calculadora'
        r'(?:\s+de\s+(suma(?:s)?|adici[oó]n|multiplicaci[oó]n|producto(?:s)?))?'
        r'\s*[.!]?(?:\s*(?:exactamente\s+)?(?:una|1)\s+(?:sola\s+)?etapa\s*[.!]?)?\s*',
        text.casefold(),
    )
    if match is None:
        return None
    operation = match.group(1)
    if operation is None:
        return ('sum','multiply')
    return ('sum',) if operation.startswith(('sum','adi')) else ('multiply',)


def preserves_calculator_intent(steps, operations):
    return (operations is None or
            (len(steps) == 1 and steps[0].get('tool') == 'calculator'
             and steps[0].get('operation') in operations))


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
        calculator = explicit_calculator_intent(text)
        if calculator is not None:
            if 'calculator' not in tools:
                return '{"steps":[]}'
            tools = ('calculator',)
        fields = {'calculator': {'operation': {'type':'string','enum':list(calculator or ('sum','multiply'))}},
                  'static_page': {'title': {'type':'string'}, 'description': {'type':'string'}}}
        literals=requested_literals(text)
        for key,spec in fields['static_page'].items():
            exact={value for field,value in literals if field==key}
            if len(exact)==1:
                spec['enum']=[next(iter(exact))]
        for tool in tools:
            if tool not in fields: continue
            props={'tool':{'type':'string','enum':[tool]},**fields[tool]}
            options.append({'type':'object','properties':props,'required':list(props),'additionalProperties':False})
        if not options: raise ValueError('no available tools')
        if model not in {m.get('name') for m in send('/api/tags')['models']}:
            raise RuntimeError('model not installed')
        count=1 if calculator is not None else explicit_stage_count(text)
        schema={'type':'object','properties':{'steps':{'type':'array','items':{'anyOf':options},'maxItems':count or 8}},'required':['steps'],'additionalProperties':False}
        if count is not None:
            schema['properties']['steps']['minItems']=count
        system='Return JSON with key steps. Use only the allowed tools. Calculator operation sum means addition; multiply means multiplication. Copy quoted title and description exactly. Do not add unrequested steps.'
        examples={'calculator':'{"tool":"calculator","operation":"sum"} or {"tool":"calculator","operation":"multiply"}', 'static_page':'{"tool":"static_page","title":"...","description":"..."}'}
        system+=' Allowed step formats: '+ '; '.join(examples[t] for t in tools if t in examples)+'. Preserve the requested order.'
        if calculator is not None:
            system+=' The user explicitly wants a calculator, not an HTML page. Allowed operations for this request: '+', '.join(calculator)+'.'
        if count is not None: system+=f' For supported requests return exactly {count} steps.'
        else: system+=' Unsupported requests: {"steps":[]}.'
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
                if not preserves_calculator_intent(steps,calculator): continue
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
            db.execute('CREATE TABLE IF NOT EXISTS mission_proposal_step_roles (proposal_id TEXT NOT NULL, stage_index INTEGER NOT NULL, role TEXT NOT NULL, PRIMARY KEY(proposal_id,stage_index))')
    def submit(self, text):
        if not isinstance(text,str) or not 1 <= len(text.strip()) <= 3300 or len(text)>3300:
            raise ValueError('invalid instruction')
        ident = hashlib.sha256(text.strip().encode()).hexdigest()
        return self._submit(text,ident,lambda:self.propose(text),parse_plan)
    def submit_bound(self,text,csv,query,sources,diagnostic_check_id=None):
        if not isinstance(text,str) or not 1<=len(text.strip())<=3300 or len(text)>3300:
            raise ValueError("invalid instruction")
        bundle=bundle_inputs(csv,query,sources,diagnostic_check_id)
        ident=hashlib.sha256(("bound:"+canonical({"instruction":text.strip(),"bundle":bundle})).encode()).hexdigest()
        if self.bound_propose is None:
            return {"id":ident,"status":"runtime_unavailable","steps":None,"mission_id":None}
        def parse(raw):
            steps=bind_plan(raw,bundle,explicit_stage_count(text))
            validate_steps(steps)
            for key,value in requested_literals(text):
                if not any(s.get("tool")=="static_page" and s.get(key)==value for s in steps):
                    raise ValueError("quoted text mismatch")
            return steps
        return self._submit(text,ident,lambda:self.bound_propose(text,tuple(bundle)),parse)
    def submit_specialist(self,role,text,csv='',query='',sources=None,diagnostic_check_id=None):
        tools=allowed(role)
        if not isinstance(text,str) or not 1<=len(text.strip())<=3300 or len(text)>3300:
            raise ValueError('invalid instruction')
        sources=[] if sources is None else sources
        bundle=bundle_inputs(csv,query,sources,diagnostic_check_id) if csv or query or sources or diagnostic_check_id is not None else {}
        if any(tool not in tools for tool in bundle):
            raise ValueError('input outside assigned role')
        if not bundle and not set(tools)&{'static_page','calculator'}:
            raise ValueError('role requires supplied inputs')
        ident=hashlib.sha256(('role:'+canonical({'role':role,'instruction':text.strip(),'bundle':bundle})).encode()).hexdigest()
        calculator=explicit_calculator_intent(text) if not bundle else None
        prompt=text+'\nHerramientas permitidas para este encargo: '+', '.join(tools)+'. No uses otras herramientas.'
        def generate():
            if calculator is not None and 'calculator' not in tools:
                return '{"steps":[]}'
            if bundle:
                if self.bound_propose is None: raise RuntimeError('bound planner unavailable')
                return self.bound_propose(prompt,tuple(bundle))
            restricted=getattr(self.propose,'specialist',None)
            return restricted(text,tools) if restricted else self.propose(prompt)
        def parse(raw):
            steps=bind_plan(raw,bundle,explicit_stage_count(text)) if bundle else parse_plan(raw)
            validate_role(role,steps)
            if not preserves_calculator_intent(steps,calculator): raise ValueError('calculator intent mismatch')
            count=explicit_stage_count(text)
            if count is not None and count!=len(steps): raise ValueError('stage count mismatch')
            for key,value in requested_literals(text):
                if not any(s.get('tool')=='static_page' and s.get(key)==value for s in steps):
                    raise ValueError('quoted text mismatch')
            return steps
        return self._submit(text,ident,generate,parse,role=role)
    def submit_manual(self, steps, instruction='Plan suministrado por el propietario'):
        """Receive a bounded owner-supplied plan; execution waits for explicit approval."""
        if isinstance(steps,str):
            steps=json.loads(steps)
        if not isinstance(instruction,str) or not 1<=len(instruction.strip())<=3300 or len(instruction)>3300:
            raise ValueError('invalid instruction')
        if not isinstance(steps,list) or not 1<=len(steps)<=8:
            raise ValueError('invalid step count')
        normalized=[]; roles=[]
        for stage in steps:
            if not isinstance(stage,dict):
                raise ValueError('invalid stage')
            role=stage.get('role')
            spec={key:value for key,value in stage.items() if key!='role'}
            if role is None:
                role=ROLE_BY_TOOL.get(spec.get('tool'))
            if not isinstance(role,str):
                raise ValueError('role required')
            validate_role(role,[spec])
            validate_steps([spec])
            normalized.append(spec);roles.append(role)
        identity={'instruction':instruction.strip(),'steps':normalized,'roles':roles}
        ident=hashlib.sha256(canonical(identity).encode()).hexdigest()
        existing=self.status(ident)
        if existing is not None:
            return existing
        payload=canonical(normalized)
        with self.worker.tx() as db:
            db.execute('INSERT OR IGNORE INTO mission_proposals VALUES (?,?,?,?,?,?)',
                       (ident,instruction,payload,'awaiting_approval',None,time.time()))
            db.executemany('INSERT OR IGNORE INTO mission_proposal_step_roles(proposal_id,stage_index,role) VALUES (?,?,?)',
                           [(ident,index,role) for index,role in enumerate(roles)])
        self.missions.record_event('received',proposal_id=ident,details={'stage_count':len(normalized)})
        self.missions.record_event('planned',proposal_id=ident,details={'stage_count':len(normalized),'roles':roles})
        self.missions.record_event('approval_requested',proposal_id=ident,details={'stage_count':len(normalized)})
        return self.status(ident)

    def _submit(self,text,ident,generate,parse,role=None):
        if self.status(ident) is not None:
            return self.status(ident)
        try:
            raw = generate()
        except Exception:
            # A temporary runtime failure is not persisted as a final decision.
            return {'id':ident,'status':'runtime_unavailable','steps':None,'mission_id':None}
        parsed=None
        try:
            parsed=parse(raw); payload=canonical(parsed); status='awaiting_approval'
        except (ValueError,TypeError):
            payload=None; status='blocked'
        with self.worker.tx() as db:
            db.execute('INSERT OR IGNORE INTO mission_proposals VALUES (?,?,?,?,?,?)',(ident,text,payload,status,None,time.time()))
            if role is not None:
                db.execute('INSERT OR IGNORE INTO specialist_assignments VALUES (?,?)',(ident,role))
            if parsed is not None:
                roles=[role]*len(parsed) if role is not None else [ROLE_BY_TOOL.get(step['tool'],'01') for step in parsed]
                db.executemany('INSERT OR IGNORE INTO mission_proposal_step_roles(proposal_id,stage_index,role) VALUES (?,?,?)',
                               [(ident,index,assigned) for index,assigned in enumerate(roles)])
        self.missions.record_event('received',proposal_id=ident,details={'role':role})
        self.missions.record_event('planned' if parsed is not None else 'blocked',proposal_id=ident,
                                   details={'stage_count':len(parsed) if parsed is not None else 0})
        if parsed is not None:
            self.missions.record_event('approval_requested',proposal_id=ident,details={'stage_count':len(parsed)})
        return self.status(ident)
    def status(self, ident):
        with self.worker.tx() as db:
            row=db.execute('SELECT steps,status,mission_id FROM mission_proposals WHERE id=?',(ident,)).fetchone()
            role=db.execute('SELECT role FROM specialist_assignments WHERE proposal_id=?',(ident,)).fetchone()
        if row is None: return None
        with self.worker.tx() as db:
            role_rows=db.execute('SELECT stage_index,role FROM mission_proposal_step_roles WHERE proposal_id=? ORDER BY stage_index',(ident,)).fetchall()
        result={'id':ident,'steps':json.loads(row[0]) if row[0] else None,'status':row[1],'mission_id':row[2],
                'roles':[assigned for _,assigned in role_rows]}
        if role: result['role']=role[0]
        return result
    def decide(self, ident, approve):
        if type(approve) is not bool:
            raise ValueError('explicit decision required')
        with self.worker.tx() as db:
            row=db.execute('SELECT steps,status FROM mission_proposals WHERE id=?',(ident,)).fetchone()
            if not row or row[1]!='awaiting_approval':
                return False
            mid=None; roles=[]
            if approve:
                steps=json.loads(row[0]);validate_steps(steps)
                role_rows=db.execute('SELECT stage_index,role FROM mission_proposal_step_roles WHERE proposal_id=? ORDER BY stage_index',(ident,)).fetchall()
                roles=[assigned for _,assigned in role_rows]
                if not roles:
                    role=db.execute('SELECT role FROM specialist_assignments WHERE proposal_id=?',(ident,)).fetchone()
                    roles=[role[0]]*len(steps) if role else [ROLE_BY_TOOL.get(step['tool'],'01') for step in steps]
                if len(roles)!=len(steps):
                    raise ValueError('proposal role map incomplete')
                for assigned,spec in zip(roles,steps):
                    validate_role(assigned,[spec])
                payload=canonical(steps)
                mid=hashlib.sha256(canonical({'steps':steps,'roles':roles}).encode()).hexdigest()
                db.execute('INSERT OR IGNORE INTO missions(id,steps,status,updated) VALUES (?,?,?,?)',(mid,payload,'active',time.time()))
                db.executemany('INSERT OR IGNORE INTO mission_step_roles(mission_id,stage_index,role) VALUES (?,?,?)',
                               [(mid,index,assigned) for index,assigned in enumerate(roles)])
            db.execute('UPDATE mission_proposals SET status=?,mission_id=?,updated=? WHERE id=?',
                       ('approved' if approve else 'rejected',mid,time.time(),ident))
        if approve:
            self.missions.record_event('mission_created',proposal_id=ident,mission_id=mid,
                                       details={'stage_count':len(roles),'roles':roles})
        self.missions.record_event('approved' if approve else 'rejected',proposal_id=ident,mission_id=mid,
                                   details={'stage_count':len(roles) if approve else 0,'roles':roles if approve else []})
        return True
