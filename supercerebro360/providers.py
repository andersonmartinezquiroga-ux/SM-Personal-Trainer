"""Isolated model adapters; remote networking disabled until free-only account is verified."""
from contextlib import closing
import os, re, json, sqlite3
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler
from core import Adapter, Core, route

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def transport(url, key, payload):
    headers={'Content-Type':'application/json'}
    if key: headers['Authorization']='Bearer '+key
    req=Request(url, data=json.dumps(payload).encode(), headers=headers, method='POST')
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        return json.loads(response.read(2_000_000))

class Quota:
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS usage (day TEXT, provider TEXT, n INTEGER, PRIMARY KEY(day,provider))')
    def reserve(self,provider,limit):
        if not isinstance(provider,str) or not provider.strip() or len(provider)>128:
            raise ValueError('invalid quota provider')
        if type(limit) is not int or limit<1:
            raise ValueError('invalid daily quota')
        day=datetime.now(timezone.utc).date().isoformat()
        with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT OR IGNORE INTO usage VALUES (?,?,0)',(day,provider))
            row=db.execute('SELECT n FROM usage WHERE day=? AND provider=?',(day,provider)).fetchone()
            if row[0]>=limit: return False
            db.execute('UPDATE usage SET n=n+1 WHERE day=? AND provider=?',(day,provider))
            return True

def select_models(prompt):
    roles=route(prompt)
    advanced=len(roles)>1 or any(r in roles for r in ('ingeniero','investigador','auditor','financiero'))
    return ('120b','20b') if advanced else ('20b','120b')

def build_core(prompt,quota,*,env=None,send=transport,free_only_verified=frozenset()):
    env=os.environ if env is None else env
    adapters=[]
    def make(provider,model,url,key,limit,external):
        def invoke(roles,text):
            if len(text)>4000: raise ValueError('input limit')
            if not quota.reserve(provider,limit): raise RuntimeError('daily cap')
            payload={'model':model,'messages':[{'role':'system','content':'Responde en español. Especialistas: '+roles+'. No inventes acciones ni fuentes.'},{'role':'user','content':text}],'max_tokens':512,'stream':False}
            result=send(url,key,payload)
            return result['choices'][0]['message']['content']
        return Adapter(provider+':'+model,invoke,True,external)
    models=select_models(prompt)
    key=env.get('GROQ_API_KEY')
    if key and 'groq' in free_only_verified:
        for model in models:
            adapters.append(make('groq','openai/gpt-oss-'+model,'https://api.groq.com/openai/v1/chat/completions',key,100,True))
    account=env.get('CLOUDFLARE_ACCOUNT_ID','')
    key=env.get('CLOUDFLARE_API_TOKEN')
    if key and re.fullmatch(r'[0-9a-fA-F]{32}',account) and 'cloudflare' in free_only_verified:
        adapters.append(make('cloudflare','@cf/openai/gpt-oss-'+models[0],'https://api.cloudflare.com/client/v4/accounts/'+account+'/ai/v1/chat/completions',key,10,True))
    local=env.get('SJM_LOCAL_QWEN_MODEL','')
    if local and re.fullmatch(r'[a-zA-Z0-9_.:/-]+',local):
        adapters.append(make('local',local,'http://127.0.0.1:11434/v1/chat/completions',None,1000,False))
    return Core(adapters,max_calls=4)
