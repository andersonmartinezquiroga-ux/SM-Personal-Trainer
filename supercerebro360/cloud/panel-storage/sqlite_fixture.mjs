import {DatabaseSync} from 'node:sqlite';
import {makeControlSlotStore} from './control_slot_store.mjs';
const plain=row=>row?{...row}:null;
export const open=file=>{
  const db=new DatabaseSync(file);db.exec('PRAGMA busy_timeout=5000');
  const api={prepare:query=>({first:async()=>plain(db.prepare(query).get()),bind:(...args)=>({
    first:async()=>plain(db.prepare(query).get(Object.fromEntries(args.map((v,i)=>[String(i+1),v])))),
    run:async()=>db.prepare(query).run(Object.fromEntries(args.map((v,i)=>[String(i+1),v]))),
  })})};
  return {db,store:makeControlSlotStore(api)};
};
