"""Chromium offline/recovery fixture: no production deployment, credentials or third parties."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
import os

HERE=Path(__file__).parent
class Fixture(BaseHTTPRequestHandler):
    fail=False
    def do_GET(self):
        if self.path=='/service-worker.js':
            data=(HERE/'service-worker.js').read_bytes();status=200;mime='text/javascript'
        elif self.path.startswith('/api/'):
            data=b'{"error":"synthetic denied"}';status=401;mime='application/json'
        elif self.fail:
            data=b'internal synthetic server diagnostic';status=503;mime='text/plain'
        else:
            data=b'<!doctype html><html><head><meta name="viewport" content="width=device-width"></head><body><h1>IA 360 prueba local</h1><script>navigator.serviceWorker.register("/service-worker.js");</script></body></html>'
            status=200;mime='text/html'
        self.send_response(status);self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def log_message(self,*args):pass

server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
Thread(target=server.serve_forever,daemon=True).start()
origin=f'http://127.0.0.1:{server.server_port}'
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_BIN'),args=['--no-sandbox'])
        for width,height in [(320,640),(360,800),(412,915)]:
            context=browser.new_context(viewport={'width':width,'height':height},service_workers='allow',is_mobile=True,has_touch=True)
            page=context.new_page();page.goto(origin)
            page.wait_for_function('navigator.serviceWorker.controller !== null')
            assert page.get_by_role('heading').inner_text()=='IA 360 prueba local'
            assert page.evaluate('async()=> (await fetch("/api/status")).status')==401
            context.set_offline(True)
            page.goto(origin+'/?test=synthetic')
            assert 'Conexión interrumpida' in page.get_by_role('heading').inner_text()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert page.get_by_role('link',name='Volver a abrir IA 360').is_visible()
            assert page.evaluate('async()=> (await caches.keys()).length')==0
            context.set_offline(False)
            page.get_by_role('link',name='Volver a abrir IA 360').click()
            assert page.get_by_role('heading').inner_text()=='IA 360 prueba local'
            Fixture.fail=True
            page.reload()
            assert 'Conexión interrumpida' in page.get_by_role('heading').inner_text()
            assert 'internal synthetic' not in page.locator('body').inner_text()
            Fixture.fail=False
            page.get_by_role('link',name='Volver a abrir IA 360').click()
            assert page.get_by_role('heading').inner_text()=='IA 360 prueba local'
            print(f'PASS {width}x{height}: offline fallback, retry, server failure, recovery, API denial and no caches')
            context.close()
        browser.close()
finally:
    server.shutdown();server.server_close()
