"""Offline Chromium owner surface. No cookie, credential or network from a real account."""
import hashlib
import json
import secrets
import select
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
LABELS={'disabled':'Ingreso deshabilitado.', 'ready':'Listo para una orden local.',
        'denied':'Acceso denegado.',
        'queued':'En cola. Aún sin ejecución confirmada.',
        'running':'WORK01 está preparando el documento.',
        'verified':'Documento terminado e integridad verificada.',
        'readback_required':'Estado sin confirmar. Solo se consultará la orden existente.'}

class Lab:
    def __init__(self,folder,*args):
        self.folder=Path(folder)
        (self.folder/'lab-only').touch()
        self.key=secrets.token_hex(32)
        self.server=subprocess.Popen(['node','delivery-lab.mjs',folder,*args],cwd=HERE,
              text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        self.send(self.key)
    def send(self,s):
        self.server.stdin.write(s+'\n')
        self.server.stdin.flush()
    def receive(self):
        if not select.select([self.server.stdout],[],[],8)[0]:
            self.server.kill()
            raise TimeoutError('local readback deadline')
        msg=json.loads(self.server.stdout.readline())
        assert list(msg)==['state'] and msg['state'] in LABELS
        return msg['state']
    def call(self,op,key=None):
        self.send(json.dumps(dict(key=key or self.key,op=op)))
        state=self.receive()
        return state
    def row(self):
        with sqlite3.connect(self.folder/'queue.db') as db:
            rows=db.execute('SELECT id,result,evidence FROM command_jobs').fetchall()
        assert len(rows)==1
        return rows[0]
    def close(self):
        self.server.stdin.close()
        assert self.server.wait(timeout=5)==0

def surface(browser,lab):
    context=browser.new_context(viewport={'width':360,'height':800},service_workers='block')
    context.route('**/*',lambda route:route.abort())
    page=context.new_page()
    page.set_default_timeout(5000)
    def owner(op):
        if op not in ('read','click'):return 'denied'
        return lab.call(op)
    page.expose_function('ownerLab',owner)
    page.set_content((HERE/'delivery-owner.html').read_text())
    return page

def visible(page,state):
    page.get_by_text(LABELS[state],exact=True).wait_for()
    assert page.locator('button').is_disabled()==(state!='ready')
    assert page.locator('output').inner_text()==LABELS[state]
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    print('OWNER',state,LABELS[state])

def run(browser):
    with tempfile.TemporaryDirectory() as tmp:
        lab=Lab(tmp)
        assert lab.call('click','00'*32)=='denied'
        page=surface(browser,lab)
        visible(page,'ready')
        print('PASS owner surface ready; invalid capability denied')
        page.evaluate("""()=>{window.seen=[];new MutationObserver(changes=>{
          for(const change of changes)for(const n of change.addedNodes)seen.push(n.textContent)
        }).observe(document.querySelector('output'),{childList:true})}""")
        page.locator('button').click()
        visible(page,'running')
        assert page.evaluate('seen')==[LABELS['queued'],LABELS['running']]
        ident,state,_=lab.row()
        assert lab.call('click')=='running'
        assert lab.row()[1]==state
        assert lab.call('finish')=='verified'
        page.evaluate('refresh()')
        visible(page,'verified')
        saved=lab.row()
        assert saved[0]==ident
        assert json.loads(state)['dispatch_attempt']==json.loads(saved[2])['attempt']
        files=list(Path(tmp).glob('deliverables/*/*/documento.txt'))
        assert len(files)==1
        sha=hashlib.sha256(files[0].read_bytes()).hexdigest()
        assert sha==json.loads(saved[2])['sha256']
        assert lab.call('fault')=='readback_required'
        page.evaluate('refresh()')
        visible(page,'readback_required')
        assert lab.call('restore')=='verified'
        page.evaluate('refresh()')
        visible(page,'verified')
        assert lab.row()==saved
        page.context.close()
        lab.close()
        lab=Lab(tmp)
        assert lab.call('click')=='verified' and lab.row()==saved
        data=files[0].read_bytes()
        files[0].write_bytes(b'x'*len(data))
        assert lab.call('read')=='readback_required'
        files[0].write_bytes(data)
        assert lab.call('read')=='verified' and lab.row()==saved
        lab.close()
        print('PASS Chromium click: queued > running > verified; rejected wrong key; one reservation and file',sha)
        print('PASS reader failure, restart, changed bytes rejected, original verified without dispatch')
    with tempfile.TemporaryDirectory() as tmp:
        lab=Lab(tmp,'--missing')
        assert lab.call('click')=='readback_required'
        before=lab.row()
        assert json.loads(before[1])['dispatch_state']=='native_admission_unknown'
        lab.close()
        lab=Lab(tmp)
        page=surface(browser,lab)
        visible(page,'readback_required')
        assert lab.call('click')=='readback_required' and lab.row()==before
        assert before[2] is None and not (Path(tmp)/'deliverables').exists()
        page.context.close()
        lab.close()
        print('PASS missing acknowledgement ID: same attempt after restart, no file, no resend')
    with tempfile.TemporaryDirectory() as tmp:
        lab=Lab(tmp,'--abort-reservation')
        assert lab.call('click')=='readback_required'
        before=lab.row()
        assert before[1:]==(None,None)
        lab.close()
        lab=Lab(tmp)
        assert lab.call('click')=='queued' and lab.row()==before
        page=surface(browser,lab)
        visible(page,'queued')
        page.context.close()
        assert not (Path(tmp)/'deliverables').exists()
        lab.close()
        print('PASS reservation rollback preserves queued row, restart never dispatches it')

    with tempfile.TemporaryDirectory() as tmp:
        lab=Lab(tmp)
        assert lab.call('rollback')=='disabled'
        lab.close()
        lab=Lab(tmp)
        page=surface(browser,lab)
        visible(page,'disabled')
        assert lab.call('click')=='disabled'
        page.context.close()
        lab.close()
        print('PASS disabled on reopen')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:run(browser)
        finally:browser.close()
