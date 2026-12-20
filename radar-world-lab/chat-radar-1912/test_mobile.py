"""Run after build.mjs from the same working directory. All network calls intercepted."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json

summary=dict(scope='aggregate_only',schema=1,source='Airtable',individual_receipts_verified=False,
             dispatchAuthorized=False,historical_records=3,opportunities_total=8,
             opportunity_statuses=[dict(status='Consulta enviada',count=8)])
data=dict(state='complete',captured_at='2026-12-19T19:00:00Z',summary=summary)
calls=[]
held=[]
def route(r):
    path=r.request.url
    if path=='https://lab.test/':
        return r.fulfill(path='radar-preview/index.html')
    if path.startswith('https://lab.test/ia360-app.js?'):
        return r.fulfill(path='radar-preview/ia360-app.js')
    if path=='https://lab.test/api/radar-aggregate':
        assert r.request.method=='GET' and not r.request.post_data
        calls.append(path)
        if status==0:
            held.append(r)
            return
        return r.fulfill(status=status,json=data)
    if r.request.resource_type in ('fetch','xhr'):
        calls.append(path)
    r.abort()

with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':360,'height':760},is_mobile=True,has_touch=True)
    page.set_default_timeout(3000)
    page.on('pageerror',lambda e:print('error',e))
    page.route('**/*',route)
    status=200
    page.goto('https://lab.test/')
    calls.clear()
    page.locator('#prompt').fill('/radar')
    page.locator('#prompt').press('Enter')
    output=page.locator('#privateRadar output')
    def expect(text):
        page.wait_for_function('(text)=>document.querySelector("#privateRadar output").textContent.includes(text)',arg=text)
    expect('Oportunidades: 8')
    assert 'Expedientes históricos: 3' in output.inner_text()
    assert calls==['https://lab.test/api/radar-aggregate'],calls
    assert page.eval_on_selector('#privateRadar','d=>d.scrollWidth<=d.clientWidth')
    assert 'Consulta enviada' not in page.evaluate('JSON.stringify(localStorage)')
    for status in (401,403,503,200):
        summary['opportunities_total']=9
        page.locator('#reloadRadar').click()
        expect('acceso' if status in (401,403) else 'verificar')
        assert 'Oportunidades' not in output.inner_text()
    status=0
    page.locator('#reloadRadar').click()
    expect('Consultando')
    page.locator('#closeRadar').click()
    assert held
    status=200
    summary['opportunities_total']=8
    page.eval_on_selector('#openRadar','b=>b.click()')
    expect('Oportunidades: 8')
    held[0].fulfill(json={**data,'summary':{**summary,'historical_records':999}})
    page.wait_for_timeout(100)
    assert '999' not in output.inner_text()
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    assert not output.text_content() and not page.locator('#privateRadar').is_visible()
    print('OK mobile /radar, GET only, totals, storage, 401/403/503, inconsistent data, close/reopen, stale response, pagehide')
    browser.close()
