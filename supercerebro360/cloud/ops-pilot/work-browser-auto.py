"""Real Chromium, offline page, disposable SQLite, bounded local WORK01."""
import hashlib
import json
import runpy
import tempfile
from pathlib import Path

kit=runpy.run_path(str(Path(__file__).with_name('delivery-acceptance.py')))
Lab,surface,visible,labels=(kit[k] for k in ('Lab','surface','visible','LABELS'))

def layout(page):
    for width,height in [(320,640),(360,800),(1280,720)]:
        page.set_viewport_size({'width':width,'height':height})
        assert page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth &&
           ['output','button'].every(sel=>{
            const el=document.querySelector(sel),box=el.getBoundingClientRect();
            return box.left>=0 && box.right<=innerWidth && box.top>=0 &&
                   box.bottom<=innerHeight && box.height>=44 && el.scrollWidth<=el.clientWidth;
           })""")
        assert len(page.screenshot())>1000

def test(browser,root):
    lab=Lab(root,'--automatic')
    try:
        page=surface(browser,lab)
        visible(page,'ready')
        layout(page)
        page.evaluate("""()=>{window.historyLab=[];
        new MutationObserver(changes=>{for(const change of changes)
          for(const node of change.addedNodes)historyLab.push(node.textContent)})
           .observe(document.querySelector('output'),{childList:true})}""")
        page.set_viewport_size({'width':360,'height':800})
        page.get_by_role('button').click()
        visible(page,'verified')
        assert page.evaluate('historyLab')==[labels['queued'],labels['verified']]
        assert page.evaluate("window.ownerLab('finish')")=='denied'
        layout(page)
        row=lab.row()
        proof=json.loads(row[2])
        doc,=Path(root).glob('deliverables/*/*/documento.txt')
        assert hashlib.sha256(doc.read_bytes()).hexdigest()==proof['sha256']
        for secret in [lab.key,root,proof['attempt'],proof['job'],proof['sha256']]:
            assert secret not in page.content()
        page.context.close()
        print('PASS Chromium automatic click, 3 viewport sizes, one file, no internal fields')
    finally:
        lab.close()
    lab=Lab(root,'--automatic')
    try:
        page=surface(browser,lab)
        visible(page,'verified')
        assert row==lab.row()
        doc.write_bytes(b'x'*proof['size'])
        page.evaluate('refresh()')
        visible(page,'readback_required')
        assert row==lab.row() and list(Path(root).rglob('documento.txt'))==[doc]
        page.context.close()
        print('PASS Chromium reopen and corruption, no second attempt')
    finally:
        lab.close()

if __name__=='__main__':
    if not __debug__:raise SystemExit(2)
    with kit['sync_playwright']() as pw,tempfile.TemporaryDirectory() as root:
        browser=pw.chromium.launch(headless=True)
        try:test(browser,root)
        finally:browser.close()
