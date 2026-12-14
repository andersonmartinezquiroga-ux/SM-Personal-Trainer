import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile,writeFile,readdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {runDiagnosticOnce,diagnosticIdentity} from './diagnostic-result.mjs';

const here=dirname(fileURLToPath(import.meta.url));
const sha=s=>createHash('sha256').update(s).digest('hex');

test('one diagnostic result survives a fresh process and is reopened without a second attempt',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'sjm-kairos-receipt-'));
 try{
  // Copy the actual journal module into a disposable lab directory: the diagnostic reads this file only.
  const source=await readFile(join(here,'task-journal.mjs'));
  await writeFile(join(dir,'task-journal.mjs'),source,{flag:'wx',mode:0o600});
  const first=await runDiagnosticOnce({dir,...diagnosticIdentity});
  assert.equal(first.ok,true);assert.equal(first.executed,true);assert.equal(first.dispatchAuthorized,false);
  assert.equal(first.state.status,'completed');assert.equal(first.state.version,3);
  assert.equal(first.result.taskId,diagnosticIdentity.taskId);assert.equal(first.result.attemptId,diagnosticIdentity.attemptId);
  assert.equal(first.result.targetSha256,sha(source));assert.equal(first.result.fingerprint,sha(JSON.stringify(Object.fromEntries(Object.entries(first.result).filter(([k])=>k!=='fingerprint')))));
  const resultFile=join(dir,'result-'+sha(diagnosticIdentity.taskId).slice(0,24)+'.json');
  const originalBytes=await readFile(resultFile,'utf8');const original=JSON.parse(originalBytes);
  assert.equal(original.resultId,first.result.resultId);assert.equal(original.fingerprint,first.result.fingerprint);
  assert.equal((await readdir(dir)).filter(n=>n.startsWith('result-')&&n.endsWith('.json')).length,1,'exactly one result artifact exists');
  const moduleUrl=new URL('./diagnostic-result.mjs',import.meta.url).href;
  const childScript=[
   'import {reopenDiagnosticResult,runDiagnosticOnce} from '+JSON.stringify(moduleUrl)+';',
   'const dir='+JSON.stringify(dir)+';const identity='+JSON.stringify(diagnosticIdentity)+';',
   'const reopened=await reopenDiagnosticResult({dir,taskId:identity.taskId});',
   "if(!reopened.ok)throw new Error('reopen:'+reopened.reason);",
   'const repeated=await runDiagnosticOnce({dir,...identity});',
   "if(repeated.ok||repeated.reason!=='already_completed_no_retry')throw new Error('retry:'+JSON.stringify(repeated));",
   'process.stdout.write(JSON.stringify({pid:process.pid,resultId:reopened.result.resultId,fingerprint:reopened.fingerprint,reopened:reopened.reopened,executed:reopened.executed,repeatReason:repeated.reason}));'
  ].join('\n');
  const child=spawnSync(process.execPath,['--input-type=module','-e',childScript],{encoding:'utf8',timeout:10000});
  assert.equal(child.status,0,child.stderr||child.stdout);
  const recovered=JSON.parse(child.stdout);
  assert.notEqual(recovered.pid,process.pid);assert.equal(recovered.reopened,true);assert.equal(recovered.executed,false);
  assert.equal(recovered.resultId,original.resultId);assert.equal(recovered.fingerprint,original.fingerprint);
  assert.equal(recovered.repeatReason,'already_completed_no_retry');
  assert.equal(await readFile(resultFile,'utf8'),originalBytes,'reopen/retry must not alter the saved result');
  const journals=(await readdir(dir)).filter(n=>n.endsWith('.json')&&!n.startsWith('result-'));
  assert.equal(journals.length,1,'exactly one task journal exists');
 }finally{await rm(dir,{recursive:true,force:true});}
});
