import {createIA360Client} from './superbrain-browser-client.mjs';
import {createTaskController} from './ia360-task-controller.mjs';
const $=id=>document.getElementById(id);
const client=createIA360Client();
const controller=createTaskController({client,storage:localStorage});
let current={state:'unavailable'},busy=false,retry=false;
const messages={
 ready:'Sesión privada comprobada. Puede guardar una orden para aprobación.',
 auth:'Acceso de propietario no verificado. No se ha enviado ninguna orden.',
 unavailable:'Conexión no confirmada. No se ha repetido ninguna orden.',
 approval:'Orden guardada. Requiere aprobación; no equivale a trabajo ejecutado.',
 running:'Orden en ejecución. Consulte su comprobante.',
 complete:'Resultado comprobado.',
 failed:'La orden terminó sin comprobante de éxito.',
 not_found:'No se encontró un comprobante. Puede reenviar la misma referencia, sin crear otra, si conserva la orden original.',
 conflict:'La referencia ya pertenece a una orden distinta. No se creó otra.',
 invalid:'Revise el sistema y el contenido de la orden.'
};
function draw(v){
 if(v.state==='stale')return;
 current=v;retry=v.state==='not_found'&&!!v.reference;
 $('task-state').textContent=v.state==='ready'&&v.reference?'Referencia conservada. Consulte su comprobante.':messages[v.state]||messages.unavailable;
 const verified=v.state==='ready'&&!v.reference;
 $('task-form').hidden=!(verified||retry);
 $('task-reference').hidden=!v.reference||v.state==='auth';
 $('task-id').textContent=v.reference?'Referencia: '+v.reference+(v.state==='complete'?' | Comprobante: '+v.receipt:''):'';
 $('task-next').hidden=!['complete','failed'].includes(v.state);
 if(retry)$('task-specialist').value=v.specialist;
 $('task-specialist').disabled=retry;
 $('task-submit').textContent=retry?'Reenviar MISMA referencia':'Guardar orden para aprobación';
}
async function run(fn){
 if(busy)return;busy=true;
 for(const id of ['task-connect','task-submit','task-receipt','task-next'])$(id).disabled=true;
 try{draw(await fn())}finally{busy=false;for(const id of ['task-connect','task-submit','task-receipt','task-next'])$(id).disabled=false}
}
$('task-connect').addEventListener('click',()=>run(()=>controller.connect()));
$('task-form').addEventListener('submit',e=>{e.preventDefault();const text=$('task-intent').value,system=$('task-specialist').value;void run(async()=>{const r=await controller.submit(text,system,{retry});if(['approval','running','complete','failed'].includes(r.state))$('task-intent').value='';return r})});
$('task-receipt').addEventListener('click',()=>run(()=>controller.receipt()));
$('task-next').addEventListener('click',()=>run(()=>controller.newReference()));
window.addEventListener('pagehide',()=>controller.disconnect());
