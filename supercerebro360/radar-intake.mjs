// Read-only intake. This module neither contacts providers nor changes the queue.
export function prepareQueue(rows){
 if(!Array.isArray(rows)||rows.length>500)throw new Error('invalid_queue');
 const seen=new Set(),out=[];
 for(const row of rows){
  if(!row||typeof row!=='object')throw new Error('invalid_row');
  if(row.assigned_worker!=='supercerebro')continue;
  if(row.task_action!=='VERIFY_ELIGIBILITY_AND_PREPARE'||row.authorizes_submission!==false)throw new Error('unexpected_scope');
  if(typeof row.case_key!=='string'||!row.case_key.trim()||row.case_key.length>256||seen.has(row.case_key))throw new Error('invalid_case_key');
  if(!Number.isInteger(row.priority_order)||row.priority_order<0)throw new Error('invalid_priority');
  let url;
  try{url=new URL(row.source_url)}catch{throw new Error('invalid_source')}
  if(url.protocol!=='https:'||url.username||url.password)throw new Error('invalid_source');
  seen.add(row.case_key);
  out.push({case_key:row.case_key,priority_order:row.priority_order,source_url:url.href,mode:'verify_and_prepare_only',submission_allowed:false});
 }
 return out.sort((a,b)=>a.priority_order-b.priority_order||a.case_key.localeCompare(b.case_key));
}
