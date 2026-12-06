const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
const start = html.indexOf('function isCentralSiga(');
const end = html.indexOf('async function sendMessage(', start);
assert.ok(start >= 0 && end > start, 'SIGA source missing');
const source = html.slice(start, end);
const response = (status = 'signal_recorded', ack = null) => ({
  data: { ok: true, status: 'signal_requested', pulse_result: { status }, registered_routes: 18, transport_ack_at: ack }, error: null
});
function harness(overrides = {}, rpcResult = response()) {
  const calls = [];
  const ctx = {
    preview: false, authorized: true, session: { access_token: 'test-only' },
    sb: { rpc: async (...args) => { calls.push(args); return rpcResult; } },
    ...overrides
  };
  vm.createContext(ctx);
  vm.runInContext(source, ctx);
  return { ctx, calls };
}
test('exact commands accepted, unrelated commands denied', () => {
  const { ctx } = harness();
  for (const q of ['SIGA', ' siga ', 'CONTROL SIGA', 'SIGA TODOS LOS RADARES', 'Control, siga todos los radares', 'CONTROL  SIGA']) assert.equal(ctx.isCentralSiga(q), true);
  for (const q of ['', null, 'SIGA Y ENVÍE', 'NO SIGA', 'SIGA RADAR 7']) assert.equal(ctx.isCentralSiga(q), false);
});
test('preview, unauthorized, missing token and missing client fail closed', async () => {
  for (const overrides of [{preview:true}, {authorized:false}, {session:null}, {session:{}}, {sb:null}]) {
    const { ctx, calls } = harness(overrides);
    await assert.rejects(ctx.sendCentralSiga('SIGA'), /sesión autorizada/);
    assert.equal(calls.length, 0);
  }
});
test('new pulse calls only owner RPC and reports 18 routes, no executed actions', async () => {
  const { ctx, calls } = harness();
  const r = await ctx.sendCentralSiga('SIGA');
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], 'sjm_kairos_owner_siga_v1');
  assert.equal(calls[0][1].p_command, 'SIGA');
  assert.equal(r.mode, 'central_siga');
  assert.equal(r.executedActions, 0);
  assert.match(r.answer, /Radares registrados: 18/);
  assert.match(r.answer, /Acuse de transporte pendiente/);
  assert.match(r.answer, /no acredita la ejecución individual/);
});
test('duplicate pulse is not reported as a new signal', async () => {
  const {ctx} = harness({}, response('already_signaled', 'test-ack'));
  const r = await ctx.sendCentralSiga('SIGA');
  assert.match(r.answer, /no se duplicó/);
  assert.match(r.answer, /acuse de transporte/);
  assert.equal(r.executedActions, 0);
});
test('RPC error and invalid result fail closed', async () => {
  for (const value of [{data:null,error:{message:'denied'}}, {data:{ok:false},error:null}, {data:null,error:null}]) {
    const {ctx} = harness({}, value);
    await assert.rejects(ctx.sendCentralSiga('SIGA'), /No se pudo verificar/);
  }
});
test('unknown server status cannot be reported as successful', async () => {
  const {ctx} = harness({}, {data:{ok:true,status:'another_siga_running'},error:null});
  const r = await ctx.sendCentralSiga('SIGA');
  assert.match(r.answer, /No se confirmó una nueva señal/);
  assert.equal(r.executedActions, 0);
});
test('routing excludes local, independent and preview modes', () => {
  assert.ok(html.includes('const centralSiga=!preview&&!independent&&!local&&isCentralSiga(q);'));
  assert.ok(html.includes('const r=centralSiga?await sendCentralSiga(q):local?await askLocalBrowserModel(q,c):await api(independent?{'));
});
