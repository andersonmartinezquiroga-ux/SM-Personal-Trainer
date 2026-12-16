"""Run with assembled, pinned test sources in argv[1]. No network beyond loopback."""
import json, sys, tempfile, subprocess, threading, shutil
import os
from pathlib import Path
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from private_qwen_gateway import build_private_gateway

def send(url, key, payload):
    assert url.startswith('http://127.0.0.1:11434/') and key is None
    return {'choices':[{'message':{'content':'ensayo local'}}]}

def check():
    with tempfile.TemporaryDirectory() as tmp:
        gw = build_private_gateway(tmp+'/memory.db',{'ia360':'i'*32,'kairos360':'k'*32},
            env={'SJM_LOCAL_QWEN_MODEL':'qwen3:4b'},send=send)
        gw.radar_reader = lambda: {'snapshot_at':'2026-12-16T10:00:00Z','jobs':{'finished':2,'total':3}}
        with gw.server() as srv:
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            proc = subprocess.Popen(['node',Path(__file__).with_name('ia360-session-fixture.mjs'),
                str(srv.server_port),tmp,root/'work/ia360-radar-panel.js'],stdout=subprocess.PIPE,text=True)
            try:
                cfg=json.loads(proc.stdout.readline())
                if os.getenv("SJM_HTTP_ONLY")=="1":
                    subprocess.run(["node",Path(__file__).with_name("check-ia360-http.mjs")],input=json.dumps(cfg),text=True,check=True,timeout=25)
                    return
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    b=pw.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'))
                    p=b.new_page(viewport={'width':360,'height':800},is_mobile=True)
                    p.goto(cfg['origin'])
                    refresh="document.querySelector('sjm-radar-panel').refreshRadar()"
                    assert p.evaluate(refresh) is None
                    p.context.add_cookies([dict(name='testsession',value=cfg['cookie'].split('=')[1],
                        url=cfg['origin'],httpOnly=True,sameSite='Strict')])
                    receipt=p.evaluate(refresh)
                    assert receipt and receipt['receiptId']!=receipt['resultId']
                    def post(url,body):
                        return p.evaluate("""async ([url,body])=>{
                         const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
                         return [r.status,await r.json()]}""",[url,body])
                    assert post('/v1/chat',{'text':'ensayo','external':True})[0]!=200
                    status,chat=post('/v1/chat',{'text':'ensayo'})
                    assert status==200 and chat['text']=='ensayo local'
                    def order(op):
                        status,x=post('/api/kairos-lab',{'operation':op,'requestId':'lab_'+chat['task_id']})
                        assert status==200, (status,x)
                        return x['receipt']
                    first,again=order('submit'),order('recover')
                    assert first['executed'] and again['reopened'] and not again['executed']
                    assert all(first[k]==again[k] for k in ('receiptId','executionId','sha256'))
                    p.context.clear_cookies()
                    assert post('/v1/chat',{'text':'ensayo'})[0]==401
                    assert p.evaluate(refresh) is None
                    print('PASS 360px, Radar, simulated chat, diagnostic and recovery, session expiry',again['executionId'])
                    b.close()
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                srv.shutdown()
if __name__=='__main__':
    check()
