import assert from "node:assert/strict";
import {runInNewContext} from "node:vm";

const [origin, token, stage, suppliedThread] = process.argv.slice(2);
assert.ok(origin && token && stage);
assert.equal(new URL(origin).hostname, "127.0.0.1");
assert.equal(new URL(origin).protocol, "http:");

const THREAD = "0123456789ab4cde8fab0123456789ab";
const OTHER_THREAD = "ffffffffffffffffffffffffffffffff";
const MARKER = "SJM-LAB-SQLCIPHER-UI-74";
const ids = [
  "ia-form","ia-key","ia-question","ia-status","ia-answer","ia-send",
  "ia-memory","ia-conversation","ia-use-memory","ia-retain","ia-new-thread","ia-forget"
];
const elements = Object.fromEntries(ids.map(id => [id, {
  value: "", checked: false, hidden: false, disabled: false, textContent: "",
  listeners: Object.create(null),
  replaceChildren() { this.textContent = ""; },
  addEventListener(event, fn) { this.listeners[event] = fn; }
}]));
const calls = [];
let confirmCount = 0;
const pageResponse = await fetch(origin + "/ia360/");
assert.equal(pageResponse.status, 200);
assert.equal(pageResponse.headers.get("cache-control"), "no-store");
const html = await pageResponse.text();
assert.match(html, /Memoria local voluntaria/);
assert.match(html, /SQLCipher/);
assert.match(html, /cifrada/i);
assert.doesNotMatch(html, /sin cifrado/i);
assert.ok(!html.includes(token), "session token must never be embedded in served HTML");
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match, "actual IA360 page script missing");

const win = {
  crypto: { randomUUID: () => "01234567-89ab-4cde-8fab-0123456789ab" },
  confirm: () => { confirmCount++; return true; },
  addEventListener() {},
  async fetch(path, options) {
    assert.equal(typeof path, "string");
    assert.ok(path.startsWith("/api/"), "UI may call only relative WORK API routes");
    assert.equal(options.method, "POST");
    assert.equal(options.mode, "same-origin");
    assert.equal(options.credentials, "omit");
    assert.equal(options.cache, "no-store");
    assert.equal(options.redirect, "error");
    assert.equal(options.referrerPolicy, "no-referrer");
    const url = new URL(path, origin);
    assert.equal(url.origin, origin, "UI request must remain on this loopback origin");
    assert.equal(url.hostname, "127.0.0.1");
    const body = JSON.parse(options.body);
    calls.push({path, body});
    return await fetch(url, {
      ...options,
      headers: {...options.headers, Origin: origin}
    });
  }
};
const doc = {getElementById: id => {
  assert.ok(elements[id], "unexpected UI element " + id);
  return elements[id];
}};
runInNewContext(match[1], {window: win, document: doc});
const el = id => elements[id];
const ask = async (question, {use=false, retain=false}={}) => {
  el("ia-key").value = token;
  el("ia-question").value = question;
  el("ia-use-memory").checked = use;
  el("ia-retain").checked = retain;
  await el("ia-form").listeners.submit({preventDefault() {}});
  assert.equal(el("ia-key").value, "", "session key must clear after each turn");
  assert.equal(el("ia-use-memory").checked, false, "use-memory consent must be one turn");
  assert.equal(el("ia-retain").checked, false, "retain consent must be one turn");
  assert.equal(el("ia-send").disabled, false, "UI must unlock after response");
  assert.match(el("ia-status").textContent, /Respondió qwen3:4b/);
  return calls.at(-1);
};

if (stage === "first") {
  assert.equal(el("ia-memory").hidden, false);
  assert.equal(calls.length, 0);

  const stateless = await ask("Consulta sin consentimiento");
  assert.deepEqual(stateless, {path:"/api/chat",body:{question:"Consulta sin consentimiento"}});

  el("ia-new-thread").listeners.click();
  assert.equal(el("ia-conversation").value, THREAD);
  const saved = await ask("Guarda este marcador sintético: " + MARKER, {retain:true});
  assert.deepEqual(saved, {
    path:"/api/chat-memory",
    body:{question:"Guarda este marcador sintético: " + MARKER,
      conversation:THREAD,use_memory:false,retain:true}
  });

  const notSaved = await ask("Este segundo turno no se debe guardar");
  assert.equal(notSaved.path, "/api/chat");
  assert.deepEqual(notSaved.body, {question:"Este segundo turno no se debe guardar"});

  const recalled = await ask("¿Cuál es el marcador sintético que te indiqué antes? Responde solo con el código.", {use:true});
  assert.equal(recalled.path, "/api/chat-memory");
  assert.ok(el("ia-answer").textContent.includes(MARKER),
    "the real IA360 UI must display the marker recovered through SQLCipher");
  assert.equal(recalled.body.conversation, THREAD);
  assert.equal(recalled.body.use_memory, true);
  assert.equal(recalled.body.retain, false);

  el("ia-conversation").value = OTHER_THREAD;
  const isolated = await ask("Consulta otro hilo", {use:true});
  assert.equal(isolated.path, "/api/chat-memory");
  assert.equal(isolated.body.conversation, OTHER_THREAD);
  assert.equal(isolated.body.use_memory, true);
  assert.ok(!el("ia-answer").textContent.includes(MARKER),
    "another conversation must not see the retained marker");
  assert.equal(calls.length, 5);
  console.log(JSON.stringify({
    stage:"first",
    thread:THREAD,
    routes:calls.map(x=>x.path),
    checkboxes_reset:true,
    session_key_cleared:true,
    actual_page_script:true,
    dom:"node vm fixture",
    ui_fetches_loopback_only:true,
    encrypted_memory_label:true
  }));
} else if (stage === "recover") {
  assert.match(suppliedThread || "", /^[0-9a-f]{32}$/);
  el("ia-conversation").value = suppliedThread;
  const recovered = await ask("¿Cuál es el marcador sintético que te indiqué antes? Responde solo con el código.", {use:true});
  assert.equal(recovered.path, "/api/chat-memory");
  assert.ok(el("ia-answer").textContent.includes(MARKER),
    "the actual IA360 UI must recover the retained marker after server restart");
  assert.equal(recovered.body.conversation, suppliedThread);
  assert.equal(recovered.body.use_memory, true);

  el("ia-conversation").value = suppliedThread;
  el("ia-key").value = token;
  await el("ia-forget").listeners.click();
  assert.equal(confirmCount, 1, "forget must require separate UI confirmation");
  assert.equal(el("ia-key").value, "");
  assert.match(el("ia-status").textContent, /Memoria de ese ID borrada/);
  assert.deepEqual(calls.at(-1), {
    path:"/api/chat-forget",
    body:{conversation:suppliedThread,confirm:true}
  });

  const afterDelete = await ask("¿Qué marcador había guardado antes? Si no hay historial, di que no hay memoria.", {use:true});
  assert.equal(afterDelete.path, "/api/chat-memory");
  assert.equal(afterDelete.body.conversation, suppliedThread);
  assert.ok(!el("ia-answer").textContent.includes(MARKER),
    "deleted encrypted memory must not be recalled");
  assert.equal(calls.length, 3);
  console.log(JSON.stringify({
    stage:"recover",
    thread:suppliedThread,
    routes:calls.map(x=>x.path),
    ui_confirmed_forget:true,
    post_delete_recall_empty:true,
    actual_page_script:true,
    dom:"node vm fixture",
    ui_fetches_loopback_only:true
  }));
} else {
  throw new Error("unknown acceptance stage");
}
