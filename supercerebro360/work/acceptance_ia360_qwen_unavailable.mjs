import assert from "node:assert/strict";
import {runInNewContext} from "node:vm";

const [origin, token] = process.argv.slice(2);
assert.ok(origin && token);
assert.equal(new URL(origin).hostname, "127.0.0.1");
assert.equal(new URL(origin).protocol, "http:");
const ids = ["ia-form","ia-key","ia-question","ia-status","ia-answer","ia-send"];
const elements = Object.fromEntries(ids.map(id => [id, {
  value: "", disabled: false, textContent: "",
  listeners: Object.create(null),
  replaceChildren() { this.textContent = ""; },
  addEventListener(event, fn) { this.listeners[event] = fn; }
}]));
const requests = [];
const win = {
  addEventListener() {},
  async fetch(path, options) {
    assert.equal(path, "/api/chat");
    assert.equal(options.method, "POST");
    assert.equal(options.mode, "same-origin");
    assert.equal(options.credentials, "omit");
    assert.equal(options.cache, "no-store");
    assert.equal(options.redirect, "error");
    assert.equal(options.referrerPolicy, "no-referrer");
    const url = new URL(path, origin);
    assert.equal(url.origin, origin);
    assert.equal(url.hostname, "127.0.0.1");
    const body = JSON.parse(options.body);
    const response = await fetch(url, {
      ...options,
      headers: {...options.headers, Origin: origin}
    });
    const observed = {path, body, status: response.status, api: await response.clone().json()};
    requests.push(observed);
    return response;
  }
};
const doc = {getElementById: id => {
  assert.ok(elements[id], "unexpected element " + id);
  return elements[id];
}};
const page = await fetch(origin + "/ia360/");
assert.equal(page.status, 200);
assert.equal(page.headers.get("cache-control"), "no-store");
const html = await page.text();
assert.match(html, /Usa el Qwen instalado/);
assert.match(html, /El motor local no está disponible\./);
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match, "IA360 local page script not found");
runInNewContext(match[1], {window: win, document: doc});
const el = id => elements[id];
el("ia-key").value = token;
el("ia-question").value = "Prueba sintética: ¿está Qwen instalado?";
await el("ia-form").listeners.submit({preventDefault() {}});
assert.equal(requests.length, 1, requests.length);
assert.deepEqual(requests[0].body, {question:"Prueba sintética: ¿está Qwen instalado?"});
assert.equal(requests[0].status, 503);
assert.deepEqual(requests[0].api, {error:"model_not_installed"});
assert.equal(el("ia-status").textContent, "El motor local no está disponible.");
assert.equal(el("ia-answer").textContent, "", "UI must not fabricate or render an answer");
assert.equal(el("ia-key").value, "", "session key must be cleared");
assert.equal(el("ia-send").disabled, false, "button must unlock after unavailable response");
console.log(JSON.stringify({
  stage:"qwen-unavailable",
  http_status:requests[0].status,
  api_error:requests[0].api.error,
  visible_status:el("ia-status").textContent,
  answer_text:el("ia-answer").textContent,
  rendered_answer:el("ia-answer").textContent.trim().length > 0,
  request_count:requests.length,
  same_origin_loopback:true,
  session_key_cleared:true
}));
