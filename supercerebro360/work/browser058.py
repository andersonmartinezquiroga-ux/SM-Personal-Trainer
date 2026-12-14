"""New mobile viewport joint test. Synthetic data, CPU, loopback only."""
import io
import secrets
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from integral_lab import gateway
from acceptance_integral_lab import serving
from acceptance_qwen_session_stability import verify_catalog, MODEL


def check(root, browser):
    code = str(100000 + secrets.randbelow(900000))
    key = secrets.token_bytes(32)
    blocked = []
    for resume in (False, True):
        token = secrets.token_urlsafe(40)
        with serving(gateway(root, io.BytesIO(key), token)) as port:
            origin = f'http://127.0.0.1:{port}'
            context = browser.new_context(viewport={'width':360,'height':800},
                                          is_mobile=True, has_touch=True, service_workers='block')
            def route(r):
                if r.request.url not in (origin+'/ia360/',origin+'/api/chat-memory'):
                    blocked.append(True)
                    return r.abort()
                r.continue_()
            context.route('**/*',route)
            p = context.new_page()
            p.goto(origin+'/ia360/')
            assert p.locator('#ia-status').get_attribute('aria-live') == 'polite'
            assert p.locator('#ia-key').input_value() == ''
            if resume:
                p.fill('#ia-conversation', thread)
                p.check('#ia-use-memory')
                question='Repite únicamente los seis dígitos del código anterior.'
            else:
                p.click('#ia-new-thread')
                thread=p.input_value('#ia-conversation')
                p.check('#ia-retain')
                question='El código es '+code+'. Responde únicamente con esos seis dígitos.'
            p.fill('#ia-key',token)
            p.fill('#ia-question',question)
            with p.expect_response(origin+'/api/chat-memory',timeout=75000) as event:
                p.click('#ia-send')
            assert event.value.status == 200
            assert event.value.json()['model'] == MODEL
            if resume:
                assert code not in event.value.request.post_data_json['question']
            p.wait_for_function("document.querySelector('#ia-answer').textContent.length > 0")
            assert p.inner_text('#ia-answer').strip().rstrip('.') == code
            assert not context.storage_state()['origins']
            context.close()
    assert not blocked
    db=(root/'.sc360-private-chat-sqlcipher/memory.sqlite').read_bytes()
    assert db and code.encode() not in db and not db.startswith(b'SQLite format')
    print('PASS Chromium 360x800 IA360 HTTP SQLCipher new_context new_server recall digest',verify_catalog(MODEL))


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            check(Path(tmp),b)
        finally:
            b.close()
