"""Single-owner loopback dashboard. Not for public hosting."""
import argparse
import hashlib
import hmac
import json
import os
import secrets
import sys
from panel_delivery import deliver, parse_sources
from health import snapshot
from probe_local import readiness
from job_control import ROUTES as JOB_ROUTES, dispatch as dispatch_job
from missions import Missions
from mission_planner import MissionPlanner, local_proposer
from bound_inputs import local_bound_proposer
from local_chat import make_chat, ChatUnavailable
from ia360_local_page import IA360_LOCAL_PAGE
from mission_panel import ROUTES as PROPOSAL_ROUTES, dispatch as dispatch_proposal
from http.server import BaseHTTPRequestHandler, HTTPServer

PAGE = '''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SJM WORK 01</title><style>body{background:#101827;color:#e2eaf4;font:20px system-ui;max-width:850px;margin:auto;padding:20px}section{border:1px solid #50749d;border-radius:14px;padding:18px;margin:15px 0}h1{color:#94c9ff}button,input,textarea{font:inherit;padding:12px;margin:6px 0;border-radius:8px;max-width:100%;box-sizing:border-box}button{background:#184f88;color:white;border:1px solid #90b7d7;cursor:pointer}input,textarea{width:100%;background:#1a263a;color:white;border:1px solid #90b7d7}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:16px}</style><h1>💼 SJM WORK AUTÓNOMO 360</h1><p>WORK 01 · Laboratorio local</p><section><label>Clave de sesión<input id="token" type="password" autocomplete="off"></label><h2>Conversación local</h2><p>Consulta al modelo instalado. No ejecuta órdenes ni conserva historial. Puede equivocarse.</p><label>Pregunta<textarea id="question" maxlength="3000" rows="3"></textarea></label><button id="ask">Preguntar a Qwen</button><pre id="answer" role="status">Sin respuesta.</pre><label>Orden<textarea id="order" rows="4">Crea una calculadora de suma</textarea></label><button id="submit">Encolar orden</button> <button id="model">Proponer con Qwen</button> <button id="run">Ejecutar siguiente</button></section><section><h2>Estado del ejecutor</h2><p>Actividad reciente y resumen de la cola local. No verifica la disponibilidad del modelo.</p><button id="health">Consultar actividad</button></section><section><h2>Misiones propuestas por Qwen</h2><p>Revisa los pasos antes de aprobar. El modelo no ejecuta herramientas directamente.</p><button id="aiPropose">Proponer misión desde la orden</button><button id="aiInputs">Proponer con datos y fuentes</button><p>Para esta opción usa los campos CSV, consulta y fuentes de abajo. Borra los campos no utilizados. El modelo solo recibe la orden y los tipos de entrada, no el contenido de los datos. Revisa antes de aprobar.</p><label><input type="checkbox" id="useDiagnostic" style="width:auto"> Incluir diagnóstico local de solo lectura en esta propuesta</label><h3>Perfiles especializados</h3><p>Comparten un ejecutor. Solo capacidades locales limitadas; no son ocho agentes autónomos.</p><button id="roles">Consultar perfiles</button><button id="diagnose">06 Diagnosticar WORK</button><p>Diagnóstico local de solo lectura, hasta 100 entregables terminados. No repara ni cambia datos existentes.</p><label>Perfil<select id="role"><option value="01">01 Programación</option><option value="02">02 Investigación</option><option value="03">03 Automatización local</option><option value="04">04 Marketing estático</option><option value="05">05 Negocios y datos</option><option value="07">07 Administración</option><option value="08">08 Ingeniería</option></select></label><label><input type="checkbox" id="useInputs" style="width:auto"> Vincular CSV y/o fuentes de abajo (borra los campos no usados)</label><button id="specialist">Proponer con perfil</button><button id="aiList">Propuestas pendientes</button><label>ID de propuesta de misión<input id="aiid"></label><button id="aiStatus">Revisar propuesta</button><button id="aiApprove">Aprobar misión</button><button id="aiReject">Rechazar misión</button></section><section><h2>Misiones</h2><p>Plan de 1–8 etapas. Cada etapa se asigna a un perfil. El plan no se ejecuta hasta recibir aprobación explícita.</p><label>Plan JSON<textarea id="missionsteps" rows="8">[{"role":"01","tool":"calculator","operation":"sum"},{"role":"02","tool":"research","query":"evidencia de prueba","sources":[{"id":"fixture.txt","text":"Evidencia sintética suministrada para la prueba de aceptación."}]},{"role":"04","tool":"static_page","title":"SJM WORK 01","description":"Entrega de prueba multietapa."},{"role":"06","tool":"workspace_diagnostic","check_id":"0123456789abcdef0123456789abcdef"}]</textarea></label><button id="missionSubmit">Proponer plan para aprobación</button><label>ID de propuesta<input id="aiid_manual"></label><label>ID de misión<input id="missionid"></label><button id="missionStatus">Consultar misión</button> <button id="missionEvents">Ver registro de misión</button> <button id="missionList">Misiones recientes</button></section><section><label>ID de propuesta o trabajo<input id="ident"></label><button id="pending">Autorizaciones pendientes</button> <button id="approve">Aprobar propuesta</button> <button id="reject">Rechazar propuesta</button> <button id="status">Consultar trabajo</button><pre id="result" role="status">Sin órdenes ejecutadas en esta sesión.</pre><button id="download">Descargar entregable</button><h2>Control de órdenes</h2><p>Los trabajos pueden pertenecer a varias misiones. Pausar o cancelar afecta a todas las que compartan el mismo ID. No interrumpe trabajos en ejecución.</p><button id="jobs">Órdenes recientes</button> <button id="pause">Pausar</button> <button id="resume">Reanudar</button> <button id="cancel">Cancelar</button> <button id="audit">Historial de controles</button></section><section><h2>Entregable de texto local</h2><p>Guarda solo el texto que indique, sin ejecutar código ni enviar nada.</p><label>Título<input id="docTitle" maxlength="240"></label><label>Contenido<textarea id="docBody" rows="5" maxlength="8192"></textarea></label><button id="document">Encolar documento TXT</button></section><section><h2>Investigación documental local</h2><label>Consulta<input id="query" maxlength="200"></label><label>Fuentes JSON<textarea id="sources" rows="5" placeholder='[{"id":"fuente.txt","text":"Contenido"}]'></textarea></label><button id="research">Encolar investigación</button><p>Solo textos suministrados. Sin búsqueda externa.</p></section><section><h2>Análisis de datos CSV</h2><p>Solo datos suministrados. Separador coma, decimal punto. No ejecuta fórmulas.</p><label>Datos CSV<textarea id="csv" rows="5">concepto,valor
A,10
B,20</textarea></label><button id="dataReport">Encolar análisis CSV</button></section><script>
const el=id=>document.getElementById(id);let busy=false;const checkId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
async function call(action,data={}){if(busy)return;busy=true;el('result').textContent='Procesando…';try{const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+el('token').value},body:JSON.stringify(data)});const j=await r.json();el('result').textContent=JSON.stringify(j,null,2);if(action==='mission-submit'&&j.id){el('aiid').value=j.id;el('aiid_manual').value=j.id;}else if(action.startsWith('ai-mission-')){if(j.id)el('aiid').value=j.id;if(j.proposal?.mission_id)el('missionid').value=j.proposal.mission_id;}else if(action.startsWith('mission-')){if(j.id)el('missionid').value=j.id;}else if(j.job_id||j.id||j.proposal?.job_id)el('ident').value=j.job_id||j.id||j.proposal.job_id;}catch(e){el('result').textContent='No se pudo conectar.';}finally{busy=false;}}
el('jobs').onclick=()=>call('job-list');el('audit').onclick=()=>call('job-audit',{id:el('ident').value});for(const action of ['pause','resume','cancel'])el(action).onclick=()=>{if(confirm('¿Aplicar '+action+' al trabajo indicado, incluidas misiones compartidas?'))call('job-control',{id:el('ident').value,action});};
el('dataReport').onclick=()=>call('data-report',{csv:el('csv').value});
el('ask').onclick=async()=>{if(busy)return;busy=true;el('ask').disabled=true;el('answer').textContent='Generando respuesta local…';try{const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+el('token').value},body:JSON.stringify({question:el('question').value})});const j=await r.json();el('answer').textContent=r.ok?j.answer:'No se recibió una respuesta válida. Comprueba el modelo y la clave.';}catch(e){el('answer').textContent='No se pudo conectar.';}finally{busy=false;el('ask').disabled=false;}};
el('health').onclick=()=>call('health');
el('submit').onclick=()=>call('submit',{instruction:el('order').value});el('model').onclick=()=>call('propose',{instruction:el('order').value});el('run').onclick=()=>call('run');el('pending').onclick=()=>call('pending');el('approve').onclick=()=>call('approve',{id:el('ident').value});el('reject').onclick=()=>call('reject',{id:el('ident').value});el('status').onclick=()=>call('status',{id:el('ident').value});
el('diagnose').onclick=()=>{if(confirm('¿Autoriza generar un diagnóstico local de solo lectura?')){const id=checkId();call('diagnostic',{check_id:id});}};
el('roles').onclick=()=>call('ai-mission-roles');el('specialist').onclick=()=>{try{const use=el('useInputs').checked;call('ai-mission-specialist',{role:el('role').value,instruction:el('order').value,csv:use?el('csv').value:'',query:use?el('query').value:'',sources:use?JSON.parse(el('sources').value||'[]'):[],check_id:el('role').value==='06'?checkId():''});}catch(e){el('result').textContent='Fuentes JSON inválidas.';}};
el('aiInputs').onclick=()=>{try{call('ai-mission-inputs',{instruction:el('order').value,csv:el('csv').value,query:el('query').value,sources:JSON.parse(el('sources').value||'[]'),check_id:el('useDiagnostic').checked?checkId():''});}catch(e){el('result').textContent='Fuentes JSON inválidas.';}};
el('aiPropose').onclick=()=>call('ai-mission-propose',{instruction:el('order').value});el('aiList').onclick=()=>call('ai-mission-list');el('aiStatus').onclick=()=>call('ai-mission-status',{id:el('aiid').value});el('aiApprove').onclick=()=>{if(confirm('¿Apruebas los pasos de esta propuesta?'))call('ai-mission-approve',{id:el('aiid').value});};el('aiReject').onclick=()=>call('ai-mission-reject',{id:el('aiid').value});
el('missionSubmit').onclick=()=>call('mission-submit',{steps:el('missionsteps').value});el('missionStatus').onclick=()=>call('mission-status',{id:el('missionid').value});el('missionEvents').onclick=()=>call('mission-events',{id:el('missionid').value});el('missionList').onclick=()=>call('mission-list');
el('document').onclick=()=>{if(confirm('¿Encolar este documento local sin enviarlo?'))call('document',{title:el('docTitle').value,body:el('docBody').value});};
el('research').onclick=()=>{try{call('research',{query:el('query').value,sources:JSON.parse(el('sources').value)});}catch(e){el('result').textContent='Fuentes JSON inválidas.';}};
el('download').onclick=async()=>{if(busy)return;busy=true;try{const r=await fetch('/api/download',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+el('token').value},body:JSON.stringify({id:el('ident').value})});if(!r.ok)throw Error();const blob=await r.blob();const u=URL.createObjectURL(blob);const a=document.createElement('a');a.href=u;a.download=r.headers.get('X-SJM-Filename')||'entregable';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);el('result').textContent='Entregable verificado.';}catch(e){el('result').textContent='No se pudo descargar el entregable.';}finally{busy=false;}};
</script></html>'''



def create_sqlcipher_lab_memory(root, key_stream):
    """Create encrypted lab memory from exactly 32 raw bytes read server-side.

    The key is read from a private input stream (normally server stdin), never
    from argv, environment variables, browser requests, repository files or logs.
    """
    raw_key = key_stream.read(33)
    if not isinstance(raw_key, bytes) or len(raw_key) != 32:
        raise ValueError("SQLCipher lab requires exactly 32 raw key bytes on server stdin")
    from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory
    return SQLCipherPrivateChatMemory(root, raw_key)


def make_server(worker, planner, console, token, port=0, *, missions=None, mission_planner=None, chat=None, chat_memory=None, model_readiness=None):
    if not isinstance(token, str) or len(token) < 32 or not token.isascii():
        raise ValueError('strong token required')
    routes = {'submit': {'instruction'}, 'propose': {'instruction'}, 'run': set(), 'pending': set(), 'approve': {'id'}, 'reject': {'id'}, 'status': {'id'}, 'research': {'query','sources'}, 'download': {'id'}, 'mission-submit': {'steps'}, 'mission-status': {'id'}, 'mission-list': set(), 'mission-events': {'id'}}
    routes.update(PROPOSAL_ROUTES)
    routes.update(JOB_ROUTES)
    routes['health'] = set()
    routes['model-readiness'] = set()
    routes['chat'] = {'question'}
    ia360_page = IA360_LOCAL_PAGE
    if chat_memory is not None:
        from private_chat_memory import PrivateChatMemory
        from ia360_memory_page import IA360_MEMORY_PAGE
        if not isinstance(chat_memory, PrivateChatMemory) or chat is None:
            raise TypeError('explicit chat and lab memory required')
        routes['chat-memory'] = {'question','conversation','use_memory','retain'}
        routes['chat-forget'] = {'conversation','confirm'}
        ia360_page = IA360_MEMORY_PAGE
        if getattr(chat_memory, 'encrypted', False):
            ia360_page = IA360_MEMORY_PAGE.replace(
                'WORK guarda en SQLite privada pero sin cifrado.',
                'WORK guarda en SQLite cifrada con SQLCipher en este laboratorio; la clave temporal permanece en el servidor.'
            )
    routes['diagnostic'] = {'check_id'}
    routes['data-report'] = {'csv'}
    routes['document'] = {'title', 'body'}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def setup(self):
            self.request.settimeout(5)
            super().setup()
        def send_data(self, status, data, kind='application/json; charset=utf-8'):
            raw = data.encode() if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            try:
                self.end_headers(); self.wfile.write(raw)
            except (ConnectionError, TimeoutError):
                # A client may disconnect during inference; do not send a second response.
                self.close_connection=True
        def trusted(self):
            host='127.0.0.1:'+str(self.server.server_port)
            return self.headers.get('Host')==host and self.headers.get('Origin') in (None,'http://'+host)
        def do_GET(self):
            if not self.trusted(): return self.send_data(403,{'error':'origin'})
            if self.path == '/ia360/':
                return self.send_data(200,ia360_page,'text/html; charset=utf-8')
            if self.path != '/': return self.send_data(404,{'error':'not_found'})
            self.send_data(200,PAGE,'text/html; charset=utf-8')
        def do_POST(self):
            self.close_connection=True; self.connection.settimeout(5)
            if not self.trusted(): return self.send_data(403,{'error':'origin'})
            auth=self.headers.get('Authorization','')
            authorized=hmac.compare_digest(auth.encode(),('Bearer '+token).encode())
            action=self.path.removeprefix('/api/') if self.path.startswith('/api/') else ''
            # For known local routes consume only the bounded body before responding.
            # Windows can reset a socket closed while request bytes remain unread.
            # Never parse or dispatch an unauthorized request.
            try:
                length=int(self.headers.get('Content-Length','0'))
                limit=400000 if action in ('research','data-report','ai-mission-inputs','ai-mission-specialist') else 18000 if action == 'document' else 16000
                valid=0 < length <= limit and not self.headers.get('Transfer-Encoding')
                if action not in routes or not valid:
                    return self.send_data(401 if not authorized else 404 if action not in routes else 400,{'error':'unauthorized' if not authorized else 'not_found' if action not in routes else 'invalid_request'})
                raw=self.rfile.read(length)
                if len(raw)!=length:raise ValueError('incomplete body')
                self.connection.settimeout(30)
                if not authorized:return self.send_data(401,{'error':'unauthorized'})
                if action in ('chat-memory','chat-forget'):
                    def unique(pairs):
                        out={}
                        for key,value in pairs:
                            if key in out: raise ValueError('duplicate memory field')
                            out[key]=value
                        return out
                    data=json.loads(raw,object_pairs_hook=unique)
                else:
                    data=json.loads(raw)
                if not isinstance(data,dict) or set(data)!=routes[action]: raise ValueError()
                if action in ('chat-memory','chat-forget'):
                    chat_memory.validate_thread(data['conversation'])
                    if action=='chat-forget':
                        if data['confirm'] is not True: raise ValueError()
                        deleted=chat_memory.forget(data['conversation'],consent=True)
                        return self.send_data(200,{'deleted':deleted})
                    if (type(data['use_memory']) is not bool or type(data['retain']) is not bool or
                            not (data['use_memory'] or data['retain']) or not isinstance(data['question'],str)):
                        raise ValueError()
                    try: return self.send_data(200,chat(data['question'],conversation=data['conversation'],
                        use_memory=data['use_memory'],retain=data['retain']))
                    except ChatUnavailable as exc: return self.send_data(503,{'error':str(exc)})
                if any(not isinstance(v,str) for k,v in data.items() if k!='sources'): raise ValueError()
                if action in JOB_ROUTES:
                    status, result = dispatch_job(worker, action, data)
                    return self.send_data(status, result)
                if action=='chat':
                    if chat is None: return self.send_data(503,{'error':'chat_unavailable'})
                    try: return self.send_data(200,chat(data['question']))
                    except ChatUnavailable as exc: return self.send_data(503,{'error':str(exc)})
                if action=='health': return self.send_data(200,snapshot(worker))
                if action=='model-readiness':
                    if model_readiness is None:
                        return self.send_data(503,{'error':'model_readiness_unconfigured'})
                    return self.send_data(200,model_readiness())
                if action in PROPOSAL_ROUTES:
                    status, result = dispatch_proposal(mission_planner, action, data)
                    return self.send_data(status, result)
                if action.startswith('mission-'):
                    if missions is None: return self.send_data(503,{'error':'missions_unavailable'})
                    if action=='mission-submit':
                        if mission_planner is None: return self.send_data(503,{'error':'mission_planner_unavailable'})
                        result=mission_planner.submit_manual(json.loads(data['steps']))
                    elif action=='mission-events':
                        result={'events':missions.events(data['id'])}
                    elif action=='mission-status':
                        result=missions.status(data['id'])
                        if result is None: return self.send_data(404,{'error':'mission_not_found'})
                    else:
                        with worker.tx() as db:
                            rows=db.execute('SELECT id,status,cursor FROM missions ORDER BY updated DESC,id LIMIT 50').fetchall()
                        result={'missions':[{'id':i,'status':s,'verified_steps':c} for i,s,c in rows]}
                    return self.send_data(200,result)
                if action=='download':
                    artifact = deliver(worker, data['id'])
                    if artifact is None: return self.send_data(409,{'error':'artifact_not_verified'})
                    name, raw = artifact
                    if missions is not None:
                        missions.record_delivery(data['id'],name,hashlib.sha256(raw).hexdigest())
                    self.send_response(200)
                    self.send_header('Content-Type','application/octet-stream')
                    self.send_header('Content-Disposition','attachment; filename="'+name+'"')
                    self.send_header('X-SJM-Filename',name)
                    self.send_header('Content-Length',str(len(raw)))
                    self.send_header('Cache-Control','no-store')
                    self.send_header('X-Content-Type-Options','nosniff')
                    try:
                        self.end_headers(); self.wfile.write(raw)
                    except (ConnectionError, TimeoutError):
                        self.close_connection=True
                    return
                if action=='diagnostic':
                    job=worker.submit_diagnostic(data['check_id'])
                    result={'job_id':job,'execution':worker.status(job),'role':'06'}
                elif action=='document':
                    job=worker.submit_document(data['title'],data['body'])
                    result={'job_id':job,'execution':worker.status(job),'role':'06'}
                elif action=='data-report':
                    job=worker.submit_data(data['csv'])
                    result={'job_id':job,'execution':worker.status(job)}
                elif action=='research':
                    job=worker.submit_research(data['query'],parse_sources(data['sources']))
                    result={'job_id':job,'execution':worker.status(job)}
                elif action=='submit': result=planner.submit(data['instruction'])
                elif action=='propose': result=console.planner.submit(data['instruction'])
                elif action=='pending': result={'pending':console.pending()}
                elif action in ('approve','reject'): result=console.decide(data['id'],action)
                elif action=='status': result={'job_id':data['id'],'execution':worker.status(data['id'])}
                else:
                    job=worker.run_once(); result={'job_id':job,'execution':worker.status(job) if job else None}
            except (ConnectionError,TimeoutError):
                self.close_connection=True
                return
            except (ValueError,UnicodeError,OSError): return self.send_data(400,{'error':'invalid_request'})
            except Exception: return self.send_data(503,{'error':'execution_unavailable'})
            self.send_data(200,result)
    return HTTPServer(('127.0.0.1',port),Handler)


def main():
    from work01 import Worker
    from planner import Planner
    from local_planner import Console,make_proposer
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--port',type=int,default=8766);p.add_argument('--model',default='qwen3:0.6b')
    memory_mode=p.add_mutually_exclusive_group()
    memory_mode.add_argument('--chat-memory-lab',action='store_true',help='Opt-in synthetic plaintext SQLite memory; legacy lab only')
    memory_mode.add_argument('--chat-memory-sqlcipher-lab',action='store_true',help='Opt-in encrypted memory; reads exactly 32 raw key bytes from server stdin')
    a=p.parse_args()
    token=os.environ.get('SJM_WORK_TOKEN') or secrets.token_urlsafe(32)
    worker=Worker(a.root); planner=Planner(worker); console=Console(worker,make_proposer(a.model))
    memory=None
    if a.chat_memory_sqlcipher_lab:
        try:
            memory=create_sqlcipher_lab_memory(a.root,sys.stdin.buffer)
        except Exception:
            p.error('SQLCipher lab memory unavailable; refusing plaintext fallback')
    elif a.chat_memory_lab:
        from private_chat_memory import PrivateChatMemory
        raw_key=os.environ.get('SJM_CHAT_MEMORY_OWNER_KEY_HEX','')
        if len(raw_key)!=64: p.error('SJM_CHAT_MEMORY_OWNER_KEY_HEX must contain 64 hexadecimal characters')
        try: owner_key=bytes.fromhex(raw_key)
        except ValueError: p.error('SJM_CHAT_MEMORY_OWNER_KEY_HEX must contain 64 hexadecimal characters')
        if len(owner_key)!=32: p.error('SJM_CHAT_MEMORY_OWNER_KEY_HEX must contain 64 hexadecimal characters')
        memory=PrivateChatMemory(a.root,owner_key)
    with make_server(worker,planner,console,token,a.port,missions=Missions(worker), mission_planner=MissionPlanner(worker,local_proposer(a.model),local_bound_proposer(a.model)),chat=make_chat(a.model,memory=memory),chat_memory=memory,model_readiness=lambda:readiness(a.model)) as server:
        print(f'Panel local: http://127.0.0.1:{server.server_port}/',flush=True)
        if not os.environ.get('SJM_WORK_TOKEN'): print('Clave de esta sesión (no compartir): '+token,flush=True)
        server.serve_forever()

if __name__=='__main__': main()
