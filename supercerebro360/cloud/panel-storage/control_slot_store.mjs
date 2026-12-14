const column = "key, state, command_id";
const one = /^([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/;
const enter = "INSERT INTO control_handoff(key,state) VALUES (?1,'requested') ON CONFLICT DO NOTHING";
const update = `UPDATE control_handoff SET state='completed',command_id=?2
 WHERE key=?1 AND state='requested'
 AND NOT EXISTS (SELECT 1 FROM control_handoff WHERE command_id=?2 AND key<>?1)
 RETURNING ${column}`;
export function makeControlSlotStore(sql){
  // The schema enforces one pending request across separate workers and devices.
  if(!sql?.prepare) throw new Error('Missing persistent slot store');
  const lookup=key=>sql.prepare(`SELECT ${column} FROM control_handoff WHERE key=?1`).bind(key).first();
  const current=()=>sql.prepare(`SELECT ${column} FROM control_handoff ORDER BY sequence DESC LIMIT 1`).first();
  const pending=()=>sql.prepare(`SELECT ${column} FROM control_handoff WHERE state='requested'`).first();
  return Object.freeze({current,pending,
    async request(key){
      if(typeof key!=='string'||!one.test(key)) throw new Error('Invalid request identifier');
      await sql.prepare(enter).bind(key).run();
      return (await lookup(key))??(await current());
    },
    async finish(key,id){
      if(typeof key!=='string'||!one.test(key)||!Number.isSafeInteger(id)||id<=0) return null;
      const row=await sql.prepare(update).bind(key,id).first();
      if(row) return row;
      const previous=await lookup(key);
      return previous?.state==='completed' && previous.command_id===id ? previous : null;
    }
  });
}
