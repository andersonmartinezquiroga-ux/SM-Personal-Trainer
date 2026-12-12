"""Controlled acceptance: real loopback Qwen, owner HTTP, opt-in lab SQLite."""
import hashlib
import http.client
import json
import secrets
from tempfile import TemporaryDirectory
import threading

from local_chat import make_chat
from private_chat_memory import PrivateChatMemory
from work_panel import make_server


def main():
    model = 'qwen3:4b'
    with TemporaryDirectory(prefix='sc360-ci-chat-') as root:
        owner_key, token = secrets.token_bytes(32), secrets.token_urlsafe(32)
        thread_id = secrets.token_hex(16)
        memory = PrivateChatMemory(root, owner_key)
        chat = make_chat(model, memory=memory)
        with make_server(None, None, None, token, chat=chat) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def fetch(method, path, body=None, authorized=False):
                conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=65)
                try:
                    headers = {'Origin': 'http://127.0.0.1:'+str(server.server_port)}
                    if authorized:
                        headers['Authorization'] = 'Bearer '+token
                    if body is not None:
                        headers['Content-Type'] = 'application/json'
                    conn.request(method,path,None if body is None else json.dumps(body),headers)
                    res=conn.getresponse()
                    return res.status, dict(res.getheaders()), res.read().decode('utf-8')
                finally:
                    conn.close()
            try:
                code, headers, page = fetch('GET','/ia360/')
                assert code == 200 and headers['Cache-Control']=='no-store'
                assert '/api/chat' in page and token not in page
                prompt = {'question':'¿Cuánto es 17 por 6? Responde únicamente con el número.'}
                assert fetch('POST','/api/chat',prompt)[0] == 401
                code, headers, raw=fetch('POST','/api/chat',prompt,authorized=True)
                assert code == 200 and headers['Cache-Control']=='no-store'
                answer=json.loads(raw)
                assert answer['model']==model and answer['scope']=='local_chat_no_tools'
                assert answer['answer'].strip().rstrip('.')=='102'
                assert not memory.path.exists(), 'ordinary chat must not retain'
            finally:
                server.shutdown()
                thread.join(timeout=5)
        # Direct memory contract, separate from the intentionally stateless HTTP route.
        seed='LAB-'+secrets.token_hex(4).upper()
        chat('Memoriza el código '+seed+' para esta conversación de prueba. Responde solo LISTO.',
             conversation=thread_id, retain=True)
        other=PrivateChatMemory(root,secrets.token_bytes(32))
        assert other.read(thread_id)==[], 'different owner must not see synthetic history'
        reopened=PrivateChatMemory(root,owner_key)
        assert seed in reopened.read(thread_id)[0]['question']
        retrieved=make_chat(model,memory=reopened)(
            '¿Cuál es el código de prueba anterior? Responde solo con el código.',
            conversation=thread_id,use_memory=True)
        assert retrieved['answer'].strip().rstrip('.').upper()==seed
        assert len(reopened.read(thread_id))==1, 'memory read may not persist a new turn'
        assert reopened.forget(thread_id,consent=True)==1
        assert reopened.read(thread_id)==[]
        print(json.dumps({'model':model,'transport':'real Ollama on loopback',
           'verified':['owner HTTP 401/200','IA 360 locally served','ordinary chat stateless',
                       'private SQLite owner boundary','real recall after reopening','explicit deletion'],
           'result_sha256':hashlib.sha256(answer['answer'].encode()).hexdigest(),
           'data':'synthetic','mobile_device_verified':False,'production':False},sort_keys=True))

if __name__=='__main__':
    main()
