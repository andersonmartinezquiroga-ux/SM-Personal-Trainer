import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const chat=await readFile(new URL('./chat.html',import.meta.url),'utf8');
const device=await readFile(new URL('./device-check.html',import.meta.url),'utf8');
const manifest=JSON.parse(await readFile(new URL('./manifest.webmanifest',import.meta.url),'utf8'));
const worker=await readFile(new URL('./service-worker.js',import.meta.url),'utf8');

test('chat voice controls have state and live descriptions',()=>{
  for(const id of ['dictate','stopdictate','speak','quiet'])
    assert.match(chat,new RegExp('id="'+id+'"[^>]*aria-describedby="voice-status"'));
  assert.match(chat,/id="dictate"[^>]*aria-pressed="false"/);
  assert.match(chat,/id="voice-status"[^>]*role="status"[^>]*aria-live="polite"/);
});
test('file controls describe the local-only workflow and allowed text types',()=>{
  assert.match(chat,/TXT, MD, CSV, JSON o LOG/);
  assert.match(chat,/id="attachment-file" accept="[^"]*\.log/);
  for(const id of ['attach-file','remove-file'])
    assert.match(chat,new RegExp('id="'+id+'"[^>]*aria-describedby="file-status"'));
  assert.match(chat,/id="file-status"[^>]*role="status"[^>]*aria-live="polite"/);
});
test('encrypted-history controls are grouped, described, and responsive',()=>{
  assert.match(chat,/role="group" aria-label="Controles de copia cifrada"/);
  for(const id of ['local-save','local-restore','local-delete'])
    assert.match(chat,new RegExp('id="'+id+'"[^>]*aria-describedby="local-history-status"'));
  assert.match(chat,/input\[type=password\][\s\S]*?min-height:52px/);
  assert.match(chat,/\.row\{display:grid;grid-template-columns:1fr/);
  assert.match(chat,/\.row\{grid-template-columns:repeat\(3,minmax\(0,1fr\)\)\}/);
});
test('diagnostic page states it only describes the current browser and is passive on load',()=>{
  assert.match(device,/capacidades del navegador donde se ejecuta/);
  assert.match(device,/no inicia el micrófono y no reproduce sonido al abrirse/);
  assert.match(device,/role="group" aria-label="Pruebas opcionales de micrófono y sonido"/);
  assert.match(device,/id="voice" type="button" aria-describedby="status"/);
});
test('PWA manifest and service worker include encrypted history without caching user data',()=>{
  assert.equal(manifest.start_url,'./chat.html');
  assert.equal(manifest.scope,'./');
  assert.equal(manifest.display,'standalone');
  assert.ok(manifest.icons.some(icon=>icon.src==='./sjm-icon.svg'&&icon.sizes.includes('192x192')&&icon.sizes.includes('512x512')));
  assert.match(worker,/chat-sealed-history\.mjs/);
  assert.doesNotMatch(worker,/localStorage|sjm360\.chat\.sealed|model weights/i);
});
