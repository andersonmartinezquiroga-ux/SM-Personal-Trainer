"""Isolated coordination and scoped SQLite memory; no network or side effects."""
from contextlib import closing
import hashlib, json, re, sqlite3, uuid

ROLES = ('director','investigador','ingeniero','empresarial','financiero',
         'creativo','comercial','operativo','comunicador','auditor')
APPS = ('ia360','kairos360')

class Memory:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, owner TEXT, app TEXT, prompt TEXT, status TEXT, result TEXT)')
    def begin(self, owner, app, prompt):
        if not owner or app not in APPS or not prompt.strip():
            raise ValueError('invalid scope or prompt')
        task = uuid.uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?)', (task,owner,app,prompt,'running',None))
        return task
    def finish(self, owner, app, task, result):
        status = 'complete' if result.get('status') == 'ok' else 'incomplete'
        with closing(sqlite3.connect(self.path)) as db, db:
            cur = db.execute('UPDATE tasks SET status=?,result=? WHERE id=? AND owner=? AND app=? AND status=\'running\'', (status,json.dumps(result,ensure_ascii=False),task,owner,app))
            if cur.rowcount != 1: raise ValueError('task unavailable')
    def pending(self, owner, app):
        with closing(sqlite3.connect(self.path)) as db, db:
            return [r[0] for r in db.execute('SELECT id FROM tasks WHERE owner=? AND app=? AND status IN (\'running\',\'incomplete\')', (owner,app))]
    def search(self, owner, app, query):
        terms = set(re.findall(r'\w+',query.casefold()))
        with closing(sqlite3.connect(self.path)) as db, db:
            rows = db.execute('SELECT prompt,result FROM tasks WHERE owner=? AND app=? AND status=\'complete\' ORDER BY rowid DESC LIMIT 100',(owner,app)).fetchall()
        scored = [(len(terms & set(re.findall(r'\w+',p.casefold()))),p,json.loads(r)) for p,r in rows]
        return [(p,r) for score,p,r in sorted(scored,key=lambda x:x[0],reverse=True)[:3] if score]

_NO_EVIDENCE = object()


class DeterministicFactOracle:
    """Independent, local equality oracle for caller-supplied structured evidence."""
    name = 'deterministic-json-equality-v1'

    @staticmethod
    def _canonical(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(',', ':'), allow_nan=False)

    @classmethod
    def _digest(cls, value):
        return hashlib.sha256(cls._canonical(value).encode('utf-8')).hexdigest()

    def verify(self, candidate_text, evidence):
        base = {'oracle': self.name, 'verified': False,
                'checked_fields': [], 'missing_evidence_fields': [],
                'discrepancies': []}
        if not isinstance(evidence, dict) or not evidence:
            return {**base, 'status': 'abstain', 'reason': 'no_evidence'}
        if not isinstance(candidate_text, str) or not candidate_text.strip():
            return {**base, 'status': 'abstain', 'reason': 'no_candidate'}
        try:
            candidate = json.loads(candidate_text)
        except (TypeError, ValueError):
            return {**base, 'status': 'abstain', 'reason': 'candidate_not_json'}
        claims = candidate.get('facts') if isinstance(candidate, dict) else None
        if not isinstance(claims, dict) or not claims:
            return {**base, 'status': 'abstain', 'reason': 'no_structured_facts'}

        missing, checked, discrepancies = [], [], []
        for field in sorted(claims):
            if field not in evidence:
                missing.append(field)
                continue
            try:
                candidate_hash = self._digest(claims[field])
                evidence_hash = self._digest(evidence[field])
            except (TypeError, ValueError):
                return {**base, 'status': 'abstain', 'reason': 'evidence_not_json'}
            checked.append(field)
            if candidate_hash != evidence_hash:
                discrepancies.append({
                    'field': field,
                    'candidate_sha256': candidate_hash,
                    'evidence_sha256': evidence_hash,
                    'reason': 'value_mismatch',
                })

        base.update({'checked_fields': checked,
                     'missing_evidence_fields': missing,
                     'discrepancies': discrepancies})
        if discrepancies:
            return {**base, 'status': 'discrepancy', 'reason': 'oracle_mismatch'}
        if missing:
            return {**base, 'status': 'abstain', 'reason': 'missing_evidence_fields'}
        return {**base, 'status': 'confirmed', 'reason': 'exact_match',
                'verified': True}

class Collective:
    def __init__(self, memory, router, invoke, max_calls=5, fact_oracle=None):
        if not 2 <= max_calls <= 5: raise ValueError('invalid call budget')
        self.memory, self.router, self.invoke, self.max_calls = memory, router, invoke, max_calls
        self.fact_oracle = fact_oracle or DeterministicFactOracle()
    def run(self, owner, app, prompt, evidence=_NO_EVIDENCE):
        task = self.memory.begin(owner,app,prompt)
        roles = list(dict.fromkeys(r for r in self.router(prompt) if r in ROLES and r not in ('director','auditor')))[:self.max_calls-2]
        roles = roles or ['comunicador'] if self.max_calls > 2 else []
        trace, drafts, failures = [], [], []
        def call(role, payload):
            try:
                result = self.invoke(role,payload)
                if not isinstance(result,str) or not result.strip(): raise ValueError('empty response')
                trace.append((role,'ok'))
                return result[:8000]
            except Exception:
                trace.append((role,'failed'))
                failures.append(role)
                return None
        for role in roles:
            answer = call(role,{'task':prompt,'drafts':[]})
            if answer: drafts.append({'role':role,'text':answer})
        combined = call('director',{'task':prompt,'drafts':drafts})
        audit = call('auditor',{'task':prompt,'drafts':drafts,'candidate':combined}) if combined else None
        # A model review is not independent factual verification.
        status = 'ok' if combined and audit and not failures else 'incomplete'
        fact_check = None
        if evidence is not _NO_EVIDENCE:
            fact_check = self.fact_oracle.verify(combined, evidence)
            if fact_check['status'] != 'confirmed':
                status = 'incomplete'
        result = {'task_id':task,'status':status,'text':combined,'review':audit,
                  'trace':trace,
                  'verified_facts':bool(fact_check and fact_check['verified']),
                  'executed_actions':[]}
        if fact_check is not None:
            result['fact_check'] = fact_check
        self.memory.finish(owner,app,task,result)
        return result
