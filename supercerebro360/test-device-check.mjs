import {test} from 'node:test';
import assert from 'node:assert/strict';
import {capabilities,microphoneProbe,report} from './device-check.mjs';
test('unknown RAM and unavailable capabilities do not pass',()=>{const c=capabilities({},{});assert.equal(c.ram_estimate_gb,null);assert.equal(c.secure,false);assert.equal(c.microphone_api,false)});
test('local Spanish voice only',()=>{const w={speechSynthesis:{getVoices:()=>[{lang:'es-CO',localService:false}]}};assert.equal(capabilities(w,{}).local_spanish_voice,false);w.speechSynthesis.getVoices=()=>[{lang:'es-CO',localService:true}];assert.equal(capabilities(w,{}).local_spanish_voice,true)});
test('decline does not request microphone',async()=>{let calls=0;const n={mediaDevices:{getUserMedia:async()=>{calls++}}};assert.equal(await microphoneProbe(n,false),'not_authorized');assert.equal(calls,0)});
test('permission denied and unsupported',async()=>{assert.equal(await microphoneProbe({},true),'unsupported');assert.equal(await microphoneProbe({mediaDevices:{getUserMedia:async()=>{throw {name:'NotAllowedError'}}}},true),'permission_denied')});
test('release every track after successful access',async()=>{let stopped=0;const t={readyState:'live',stop(){stopped++}};const n={mediaDevices:{getUserMedia:async constraints=>{assert.deepEqual(constraints,{audio:true,video:false});return {getAudioTracks:()=>[t],getTracks:()=>[t,t]}}}};assert.equal(await microphoneProbe(n,true),'access_granted');assert.equal(stopped,2)});
test('report is bounded and no inference claim',()=>{const r=report({secure:true,secret:'private',ram_estimate_gb:4},'arbitrary','yes');assert.equal(r.microphone,'not_tested');assert.equal(r.inference,'not_tested');assert.equal(r.speaker_user_confirmed,'yes');assert.equal('secret' in r,false)});
