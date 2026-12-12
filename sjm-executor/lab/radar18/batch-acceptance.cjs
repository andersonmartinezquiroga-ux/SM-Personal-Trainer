const {PGlite}=require(process.env.PGLITE_PACKAGE || '@electric-sql/pglite');
const assert=require('node:assert/strict');
(async()=>{const db=new PGlite();const [v2,v3,advance,discovery]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const sql=async q=>(await db.query(q)).rows;
try{
await db.exec(
"create schema sjm_ops;"+
"create table sjm_ops.control_continuity_checkpoints_v1(revision bigint,summary jsonb);"+
"create table sjm_ops.c360_mando18_routing_v1(order_id bigint,radar_id int,tarea text,creado timestamptz, mission text,last_evidence_at timestamptz,route text,route_priority bigint);"+
"create table sjm_ops.mando18(id bigint primary key,radar int,finalizado timestamptz);"+
"create view sjm_ops.mando18_disponibles as select id,radar from sjm_ops.mando18 where finalizado is null;"+
"create table sjm_ops.mando18_modo(id bigint,pausa bool);"+
"create table sjm_ops.mando18_avances(orden bigint,referencia text,detalle text,fecha timestamptz default now(),primary key(orden,referencia));"+
"create table sjm_ops.control360_radar_queue_reconciled_v4(source_system text,source_id text,resolved_radar int,organization text,opportunity text,official_url text,next_action text,permiso_ejecucion bool,deadline timestamptz,last_changed_at timestamptz,pendiente_de_gestion_corregido bool);"+
"create function sjm_ops.c360_radar_claim_gate_v1(text,text,int) returns jsonb language sql as $$select '{}'::jsonb$$;"+
"insert into sjm_ops.mando18 select i,((i-1)%6)+1,null::timestamptz from generate_series(1,12)i;"+
"insert into sjm_ops.c360_mando18_routing_v1 select i,((i-1)%6)+1,case when i<=6 then 'siga' else 'buscar' end,now()-interval '36 hours','fixture',case when i>6 then now()-interval '3 hours' end,'europa_mena',i from generate_series(1,12)i;"+
"insert into sjm_ops.mando18_avances(orden,referencia,detalle,fecha) select i,'fixture','blocked test',now()-interval '3 hours' from generate_series(7,12)i;");
const sig="(p_route text) returns table(order_id bigint, radar_id integer, mission text, tarea text, route text, last_advance_at timestamptz, last_reference text, last_hint text, closure_candidates jsonb) language sql stable as $$";
await db.exec("create function sjm_ops.radar_mundial_operational_batch_v2"+sig+v2+"$$;");
await db.exec("create function sjm_ops.lab_fair_batch"+sig+v3+"$$;");
await db.exec("create function sjm_ops.mando18_record_advance_v1(p_order bigint,p_route text,p_reference text,p_detail text) returns text language plpgsql as $$"+advance+"$$;");
await db.exec("create function sjm_ops.radar_mundial_record_discovery_v1(p_order bigint,p_route text,p_cycle_id uuid,p_outcome text,p_sources_checked int,p_findings int,p_detail text) returns jsonb language plpgsql as $$"+discovery+"$$;");
const v2rows=await sql("select order_id,tarea from sjm_ops.radar_mundial_operational_batch_v2('europa_mena')");
const v3rows=await sql("select order_id,tarea from sjm_ops.lab_fair_batch('europa_mena')");
assert.equal(v2rows.filter(r=>r.tarea==='buscar').length,0);
assert.equal(v3rows.filter(r=>r.tarea==='buscar').length,3);assert.equal(v3rows.length,6);
assert.deepEqual(v3rows.filter(r=>r.tarea==='buscar').map(r=>Number(r.order_id)),[7,8,9]);
assert.deepEqual(await sql("select * from sjm_ops.lab_fair_batch('america')"),[]);
await db.exec("insert into sjm_ops.mando18 values (13,1,null); insert into sjm_ops.c360_mando18_routing_v1 values (13,1,'buscar',now(), 'fixture',null,'europa_mena',13)");
const rec=(await sql("select sjm_ops.radar_mundial_record_discovery_v1(13,'europa_mena','11111111-1111-4111-8111-111111111111','completed',1,0,'synthetic completion accepted') report"))[0].report;
assert.equal(rec.status,'recorded');assert.equal(rec.outcome,'no_findings');
assert.equal((await sql("select finalizado from sjm_ops.mando18 where id=13"))[0].finalizado,null);
assert.equal((await sql("select count(*)::int n from sjm_ops.mando18_avances where orden=13"))[0].n,1);
// Repeat in the exact function name, then roll back to byte-identical baseline.
const body=async()=> (await sql("select md5(p.prosrc) value from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='sjm_ops' and p.proname='radar_mundial_operational_batch_v2'"))[0].value;
const baseline=await body();
assert.equal(baseline,'f05700c3e35b14bb1644de104b2e844e');
await db.exec("begin; create or replace function sjm_ops.radar_mundial_operational_batch_v2"+sig+v3+"$"+"$;");
assert.notEqual(await body(),baseline);
const preferred=(await sql("select order_id from sjm_ops.radar_mundial_operational_batch_v2('europa_mena') where tarea='buscar'")).map(r=>Number(r.order_id));
assert.equal(preferred.length,3);
await db.exec("rollback;");
assert.equal(await body(),baseline);
assert.deepEqual(await sql("select * from sjm_ops.radar_mundial_operational_batch_v2('america')"),[]);
assert.equal((await sql('select count(*)::int n from sjm_ops.mando18 where finalizado is not null'))[0].n,0);
console.log('PGlite PASS: original aged explicit 0/6; proposed 3 explicit+3 SIGA; America gate closed; actual writer completed->advance only, finalizado NULL; transaction rollback restores exact hash and gates.');
}finally{await db.close();}
})().catch(e=>{console.error(e);process.exitCode=1})
