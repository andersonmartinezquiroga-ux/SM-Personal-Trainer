"""Acceptance: IA 360 exact browser script with genuine WORK loopback HTTP.
Uses a simulated DOM and deterministic Ollama transport; no production or Android.
Run: PYTHONPATH=.. python acceptance_ia360_loopback.py
"""
import json
from work_panel import make_server
from local_chat import make_chat
from private_chat_memory import PrivateChatMemory
class SpyMemory(PrivateChatMemory):
 def __init__(self): pass
 def bounded_context(self,*args,**kwargs): raise AssertionError('no browser memory opt-in')
 def remember(self,*args,**kwargs): raise AssertionError('no browser memory opt-in')
def fixture(path, payload=None):
 if path=='/api/tags': return {'models':[{'name':'qwen3:4b'}]}
 assert path=='/api/chat'
 assert len(payload['messages'])==2
 question=payload['messages'][-1]['content']
 print('Fixture inference accepted.',flush=True)
 return {'done':True,'done_reason':'stop','message':{'content':json.dumps({'answer':'<b>fixture solamente</b> · '+question})}}
from threading import Thread
import subprocess
with make_server(None,None,None,'w56-test-only-not-a-real-token-1234',port=0,chat=make_chat('qwen3:4b',send=fixture,memory=SpyMemory())) as server:
 t=Thread(target=server.serve_forever,daemon=True);t.start()
 try: subprocess.run(['node','-e',"const a=require('node:assert/strict'),vm=require('node:vm'),origin=process.argv[1],key='w56-test-only-not-a-real-token-1234'; (async()=>{const r=await fetch(origin+'/ia360/');a.equal(r.status,200);a.equal(r.headers.get('cache-control'),'no-store');const html=await r.text();a.ok(!html.includes(key));const list={};let submit,requests=0;for(const id of ['ia-form','ia-key','ia-question','ia-answer','ia-status','ia-send'])list[id]={value:'',textContent:'',disabled:true,replaceChildren(){this.textContent=''},addEventListener(k,f){submit=f}}; const window={addEventListener(){},async fetch(url,o){a.equal(list['ia-key'].value,'');a.equal(url,'/api/chat');a.equal(o.credentials,'omit');a.equal(o.redirect,'error');requests++;return await fetch(origin+url,{...o,headers:{...o.headers,Origin:origin}})}};vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{window,document:{getElementById:id=>list[id]}});a.equal(requests,0);for(const [token,q] of [['x'.repeat(32),'no llega'],[key,'tenue-A'],[key,'tenue-B']]){list['ia-key'].value=token;list['ia-question'].value=q;await submit({preventDefault(){}});if(token!==key){a.match(list['ia-status'].textContent,/no válida/);a.equal(list['ia-answer'].textContent,'')}else a.equal(list['ia-answer'].textContent,'<b>fixture solamente</b> · '+q)}a.equal(requests,3);a.equal(list['ia-key'].value,'');const reject=await fetch(origin+'/api/chat',{method:'POST',headers:{Authorization:'Bearer '+key,Origin:'https://example.org','Content-Type':'application/json'},body:JSON.stringify({question:'no llega'})});a.equal(reject.status,403);console.log('PASS: WORK056 exact HTML live loopback 401/403/200/200, two isolated literal replies, no memory or shell writes')})().catch(e=>{console.error(e);process.exitCode=1});",'http://127.0.0.1:'+str(server.server_port)],check=True,timeout=20)
 finally: server.shutdown();t.join()
