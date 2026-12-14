// Execute the actual inline script with minimal DOM doubles and the real local server.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {randomBytes} from 'node:crypto';
import {mkdtempSync,readFileSync,writeFileSync,rmSync,readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
import {runInNewContext} from 'node:vm';

test('local button script completes without finish RPC and refuses malformed key', {timeout:15000}, async t=>{
 const root=mkdtempSync(join(tmpdir(),'work-button-'));
 writeFileSync(join(root,'lab-only'),'');
 const child=spawn(process.execPath,['delivery-lab.mjs',root,'--automatic'],{stdio:['pipe','pipe','inherit']});
 t.after(()=>{child.kill();rmSync(root,{recursive:true,force:true});});
 const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
 const secret=randomBytes(32).toString('hex');
 child.stdin.write(secret+'\n');
 async function call(op,key=secret){
   child.stdin.write(JSON.stringify({key,op})+'\n');
   const msg=JSON.parse((await lines.next()).value);
   assert.deepEqual(Object.keys(msg),['state']);
   return msg.state;
 }
 assert.equal(await call('click',secret+'xx'),'denied');
 const button={},seen=[],output={set textContent(value){seen.push(value)}};
 const ops=[];
 const window={ownerLab:op=>{ops.push(op);return call(op)}};
 const document={querySelector:sel=>sel==='button'?button:output};
 const html=readFileSync('delivery-owner.html','utf8');
 await runInNewContext(html.split('<script>')[1].split('</script>')[0],{window,document});
 assert.equal(button.disabled,false);
 await button.onclick();
 assert.deepEqual(ops,['read','click','read']);
 assert.deepEqual(seen,['Listo para una orden local.','En cola. Aún sin ejecución confirmada.',
   'Documento terminado e integridad verificada.']);
 assert.equal(button.disabled,true);
 assert.equal(readdirSync(join(root,'deliverables')).length,1);
 const done=once(child,'exit');
 child.stdin.end();
 assert.equal((await done)[0],0);
});

test('closing after the queued response requires no second RPC', {timeout:15000},async t=>{
 const root=mkdtempSync(join(tmpdir(),'work-close-'));
 writeFileSync(join(root,'lab-only'),'');
 t.after(()=>rmSync(root,{recursive:true,force:true}));
 for(const [op,expected] of [['click','queued'],['read','verified']]){
   const child=spawn(process.execPath,['delivery-lab.mjs',root,'--automatic'],{stdio:['pipe','pipe','inherit']});
   const done=once(child,'exit'),key=randomBytes(32).toString('hex');
   child.stdin.end(key+'\n'+JSON.stringify({key,op})+'\n');
   let output='';
   for await(const part of child.stdout)output+=part;
   assert.equal((await done)[0],0);
   assert.deepEqual(JSON.parse(output),{state:expected});
 }
});
