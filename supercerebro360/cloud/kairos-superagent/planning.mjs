// Lab planning only. States must be validated by trusted host from journal; no dispatch or native admission. Priority 0–100, higher first.
export function planGraph(tasks,states){
 const blocked=reason=>({status:"blocked",reason,ready:[],dispatchAuthorized:false});
 const id=x=>typeof x==="string"&&/^[A-Za-z0-9._:-]{1,128}$/.test(x);
 if(!Array.isArray(tasks)||tasks.length>100||!Array.isArray(states))return blocked("invalid_input");
 const by=new Map(),history=new Map();
 for(const t of tasks){if(!t||!id(t.id)||by.has(t.id)||!Array.isArray(t.dependsOn)||new Set(t.dependsOn).size!==t.dependsOn.length||!t.dependsOn.every(id)||!Number.isInteger(t.priority)||t.priority<0||t.priority>100||t.authorized!==true||t.costCop!==0||!["read_only","local_compute"].includes(t.mode))return blocked("invalid_task");by.set(t.id,t);}
 for(const s of states){if(!s||!by.has(s.taskId)||history.has(s.taskId)||!["prepared","reserved","uncertain","completed","cancelled"].includes(s.status))return blocked("invalid_history");history.set(s.taskId,s.status);}
 for(const t of tasks)if(t.dependsOn.some(d=>!by.has(d)))return blocked("missing_dependency");
 const visited=new Set(),active=new Set();
 function visit(k){if(active.has(k))return false;if(visited.has(k))return true;active.add(k);for(const d of by.get(k).dependsOn)if(!visit(d))return false;active.delete(k);visited.add(k);return true;}
 for(const k of by.keys())if(!visit(k))return blocked("cycle");
 const ready=[],waiting=[],reconcile=[],closed=[];
 for(const t of tasks){const s=history.get(t.id);if(s==="completed"||s==="cancelled"){closed.push(t.id);continue;}if(s==="reserved"||s==="uncertain"){reconcile.push(t.id);continue;}if(t.dependsOn.every(d=>history.get(d)==="completed"))ready.push(t.id);else waiting.push(t.id);}
 ready.sort((a,b)=>by.get(b).priority-by.get(a).priority||(a<b?-1:a>b?1:0));
 return {status:"planned",ready,waiting,reconcile,closed,dispatchAuthorized:false};
}
