"""Serve only the isolated browser planning assets, with no executor or credentials."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = {'/':'browser_lab.html','/browser_lab.mjs':'browser_lab.mjs','/browser_plan.mjs':'browser_plan.mjs'}
CSP = "default-src 'none'; script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval' blob:; connect-src https://cdn.jsdelivr.net https://huggingface.co https://*.huggingface.co https://*.hf.co; worker-src 'self' blob:; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def make_server(port=8767):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
                self.send_error(403);return
            name=ASSETS.get(self.path)
            if not name:
                self.send_error(404);return
            raw=(HERE/name).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8' if name.endswith('.html') else 'text/javascript; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Content-Security-Policy',CSP)
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers();self.wfile.write(raw)
        def do_POST(self): self.send_error(405)
    return HTTPServer(('127.0.0.1',port),Handler)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8767);a=p.parse_args()
    with make_server(a.port) as s:
        print(f'Laboratorio sin Ollama: http://127.0.0.1:{s.server_port}/',flush=True)
        try:s.serve_forever()
        except KeyboardInterrupt:pass

if __name__=='__main__':main()
