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

RFC9110_SOURCE_URL = 'https://www.rfc-editor.org/rfc/rfc9110.txt'
RFC9110_DOCUMENT = 'RFC 9110 — HTTP Semantics'
RFC9110_VERSION = 'RFC 9110 — June 2022'
RFC9110_SECTION = '15.5.5'
RFC9110_FIELD = 'http_status_404_phrase'
RFC9110_SNAPSHOT_SHA256 = '62070bbe20286e52443fa3c61fc2a1d7364be37ab415ce3f43d04013d7e9f1ee'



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


    def verify_primary_snapshot(self, candidate_text, snapshot, source_url=None,
                                document_version=None, section=None):
        """Verify against one pinned RFC 9110 excerpt; never performs network I/O."""
        base = {'oracle': self.name, 'verified': False,
                'checked_fields': [], 'missing_evidence_fields': [],
                'discrepancies': []}
        if snapshot is None:
            return {**base, 'status': 'abstain', 'reason': 'no_evidence'}
        if not isinstance(snapshot, bytes):
            return {**base, 'status': 'abstain', 'reason': 'invalid_snapshot_type'}
        if source_url != RFC9110_SOURCE_URL:
            return {**base, 'status': 'abstain', 'reason': 'source_url_mismatch'}
        if document_version != RFC9110_VERSION:
            return {**base, 'status': 'abstain', 'reason': 'source_version_mismatch'}
        if section != RFC9110_SECTION:
            return {**base, 'status': 'abstain', 'reason': 'source_section_mismatch'}

        snapshot_sha256 = hashlib.sha256(snapshot).hexdigest()
        if snapshot_sha256 != RFC9110_SNAPSHOT_SHA256:
            return {**base, 'status': 'abstain',
                    'reason': 'source_snapshot_hash_mismatch',
                    'snapshot_sha256': snapshot_sha256,
                    'expected_snapshot_sha256': RFC9110_SNAPSHOT_SHA256}
        try:
            source_text = snapshot.decode('ascii')
        except UnicodeDecodeError:
            return {**base, 'status': 'abstain', 'reason': 'source_snapshot_encoding_invalid'}
        match = re.fullmatch(
            r'15\\.5\\.5\\.[ \\t]+404[ \\t]+(?P<phrase>[A-Za-z]+(?: [A-Za-z]+)*)\\n',
            source_text)
        if not match:
            return {**base, 'status': 'abstain', 'reason': 'source_field_not_found'}

        # The fact value is parsed only from the authenticated snapshot bytes.
        extracted = match.group('phrase')
        result = self.verify(candidate_text, {RFC9110_FIELD: extracted})
        result['source'] = {
            'url': RFC9110_SOURCE_URL,
            'document': RFC9110_DOCUMENT,
            'version': RFC9110_VERSION,
            'section': RFC9110_SECTION,
            'field': RFC9110_FIELD,
            'extracted_value': extracted,
            'snapshot_sha256': snapshot_sha256,
            'integrity_verified': True,
            'ci_mode': 'offline_pinned_snapshot',
        }
        return result

class Collective:
    def __init__(self, memory, router, invoke, max_calls=5):
        if not 2 <= max_calls <= 5: raise ValueError('invalid call budget')
        self.memory, self.router, self.invoke, self.max_calls = memory, router, invoke, max_calls
        self.fact_oracle = DeterministicFactOracle()
    def run(self, owner, app, prompt, evidence=_NO_EVIDENCE, primary_source=_NO_EVIDENCE):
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
        if primary_source is not _NO_EVIDENCE:
            if evidence is not _NO_EVIDENCE:
                fact_check = {'oracle': self.fact_oracle.name, 'verified': False,
                              'status': 'abstain', 'reason': 'multiple_evidence_inputs',
                              'checked_fields': [], 'missing_evidence_fields': [],
                              'discrepancies': []}
            elif isinstance(primary_source, dict):
                try:
                    fact_check = self.fact_oracle.verify_primary_snapshot(
                        combined, **primary_source)
                except TypeError:
                    fact_check = {'oracle': self.fact_oracle.name, 'verified': False,
                                  'status': 'abstain', 'reason': 'invalid_source_metadata',
                                  'checked_fields': [], 'missing_evidence_fields': [],
                                  'discrepancies': []}
            else:
                fact_check = self.fact_oracle.verify_primary_snapshot(combined, None)
        else:
            fact_check = self.fact_oracle.verify(
                combined, None if evidence is _NO_EVIDENCE else evidence)
        if ((evidence is not _NO_EVIDENCE or primary_source is not _NO_EVIDENCE)
                and fact_check['status'] != 'confirmed'):
            status = 'incomplete'
        result = {'task_id':task,'status':status,'text':combined,'review':audit,
                  'trace':trace,
                  'verified_facts':bool(fact_check and fact_check['verified']),
                  'executed_actions':[]}
        result['fact_check'] = fact_check
        self.memory.finish(owner,app,task,result)
        return result
