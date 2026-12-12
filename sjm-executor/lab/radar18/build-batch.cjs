// build_legacy_batch_candidate.cjs — read JSON of function bodies from stdin.
// This only generates SQL; it never connects to a DB or alters one.
const { createHash } = require('node:crypto');
const { readFileSync } = require('node:fs');
const [mode = 'emit'] = process.argv.slice(2);
const f = JSON.parse(readFileSync(0,'utf8'));
const byName = Object.fromEntries(f.map(row=>[row.proname,row.prosrc]));
const raw = byName.radar_mundial_operational_batch_v2;
const hash = text=>createHash('md5').update(text).digest('hex');
if (hash(raw)!=='f05700c3e35b14bb1644de104b2e844e') throw new Error('Unexpected base hash');
if (hash(byName.mando18_record_advance_v1)!=='ed0bb7ba8c0ab865f001e60b6b6ff2bc') throw new Error('Unexpected advance writer hash');
if (hash(byName.radar_mundial_record_discovery_v1)!=='297876420dabaf7f740ed5074e2c1110') throw new Error('Unexpected cycle writer hash');
const start=raw.indexOf('), orders AS MATERIALIZED (');
const end=raw.indexOf('), pending AS MATERIALIZED (');
const section=raw.slice(start,end);
const from=section.indexOf('FROM sjm_ops');
const order=section.indexOf(' ORDER BY\n CASE');
const pref=section.indexOf('CASE WHEN p_route');
const last=section.indexOf(' THEN 0 ELSE 1 END');
if ([start,end,from,order,pref,last].some(i=>i<0)) throw new Error('Unknown body layout');
const finite=section.slice(pref,last).replace("      AND r.creado >= now()-interval '2 hours'\n","");
if (finite.includes('2 hours')) throw new Error('Time window not removed');
const candidate=raw.slice(0,start)+
'), lane_candidates AS MATERIALIZED (\n SELECT r.*, ('+finite+
' THEN true ELSE false END) AS unfinished_explicit\n '+section.slice(from,order).trimEnd()+
'\n), lane_ranks AS MATERIALIZED (\n SELECT c.*, row_number() OVER ('+
'\n  PARTITION BY c.unfinished_explicit ORDER BY c.last_evidence_at NULLS FIRST,c.route_priority,c.order_id'+
'\n ) AS lane_rank\n FROM lane_candidates c\n), orders AS MATERIALIZED ('+
'\n SELECT r.* FROM lane_ranks r\n ORDER BY'+
"\n CASE WHEN p_route='cierre' THEN 0 WHEN r.lane_rank<=3 THEN 0 ELSE 1 END,"+
'\n r.last_evidence_at NULLS FIRST,r.route_priority,r.order_id LIMIT 6\n'+raw.slice(end);
if (mode==='emit') process.stdout.write(candidate);
else if (mode==='fixture-input') process.stdout.write(JSON.stringify([raw,candidate,byName.mando18_record_advance_v1,byName.radar_mundial_record_discovery_v1]));
else throw new Error('Invalid mode');
