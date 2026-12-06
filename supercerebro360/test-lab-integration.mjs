import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createLocalBridge,selectRoles} from './local-bridge.mjs';
import {suite,evaluateSpecialists} from './specialist-benchmark.mjs';
import {cases,benchmark} from './benchmark.mjs';
const engine=fn=>({chat:{completions:{create:fn}}});
const response=text=>({choices:[{message:{content:text}}]});
test('actual router selects each of the ten intended roles',()=>{
 for(const c of suite) assert.ok(selectRoles(c.prompt).includes(c.role),c.role);
});
test('specialist evaluation through actual bridge and mock inference',async()=>{
 const answers=new Map(suite.map(c=>[c.prompt,c.expected]));
 const bridge=createLocalBridge(()=>engine(async opts=>response(answers.get(opts.messages.at(-1).content))));
 const r=await evaluateSpecialists(bridge);
 assert.equal(r.passed,10);assert.equal(r.routed,10);assert.equal(r.mode,'simulated');
});
test('basic evaluation through actual bridge and mock inference',async()=>{
 const answers=new Map(cases.map((c,i)=>[c.question,['102','Eva','Good morning','AZUL'][i]]));
 const bridge=createLocalBridge(()=>engine(async opts=>response(answers.get(opts.messages.at(-1).content))));
 assert.equal((await benchmark(bridge)).passed,4);
});
test('unloaded runtime never yields a passing evaluation',async()=>{
 const r=await evaluateSpecialists(createLocalBridge(()=>null));
 assert.equal(r.passed,0);assert.ok(r.results.every(x=>x.status==='error'));
});
test('failed inference never produces a passing evaluation',async()=>{
 const r=await evaluateSpecialists(createLocalBridge(()=>engine(async()=>{throw Error('unavailable')})));
 assert.equal(r.passed,0);assert.ok(r.results.every(x=>x.status==='error'));
});
