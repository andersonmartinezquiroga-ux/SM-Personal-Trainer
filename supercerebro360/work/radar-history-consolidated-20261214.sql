CREATE OR REPLACE VIEW sjm_ops.radar_history_identity_v1 WITH (security_invoker=true) AS
WITH base AS (
 SELECT r.source_system,r.source_id,r.resolved_radar,r.organization,r.opportunity,r.raw_status,r.review_stage,r.verification_level,r.last_changed_at,r.official_url,
 coalesce(nullif(r.payload->>'case_key',''),nullif(r.payload->>'original_key',''),case when r.source_system='cases' then r.source_id end) AS original_key,
 coalesce(c.case_key,cc.case_key) AS linked_case,
 CASE WHEN nullif(trim(r.organization),'') IS NOT NULL AND nullif(trim(r.opportunity),'') IS NOT NULL AND nullif(trim(r.official_url),'') IS NOT NULL THEN
 md5(concat_ws(chr(31),regexp_replace(lower(trim(r.organization)),'[[:space:]]+',' ','g'),regexp_replace(lower(trim(r.opportunity)),'[[:space:]]+',' ','g'),regexp_replace(trim(r.official_url),'/+$',''),coalesce(r.payload->>'cycle',''))) END AS signature
 FROM sjm_ops.control360_radar_resolved_v3 r
 LEFT JOIN sjm_ops.cases c ON c.case_key=coalesce(nullif(r.payload->>'case_key',''),nullif(r.payload->>'original_key',''),r.source_id)
 LEFT JOIN sjm_ops.control360_radar_queue_reconciled_v4 v ON v.source_system=r.source_system AND v.source_id=r.source_id
 LEFT JOIN sjm_ops.cases cc ON cc.case_key=v.case_key_conciliado
), keys AS (
 SELECT original_key,min(linked_case) AS linked_case FROM base WHERE original_key IS NOT NULL GROUP BY original_key HAVING count(DISTINCT linked_case)=1
), keyed AS (
 SELECT b.*,coalesce(b.linked_case,k.linked_case) AS canonical_case FROM base b LEFT JOIN keys k USING(original_key)
), signatures AS (
 SELECT signature,min(canonical_case) AS canonical_case,count(DISTINCT canonical_case) AS n,count(DISTINCT original_key) AS key_count
 FROM keyed WHERE signature IS NOT NULL GROUP BY signature
)
SELECT b.source_system,b.source_id,b.resolved_radar,b.organization,b.opportunity,b.raw_status,b.review_stage,b.verification_level,b.last_changed_at,b.official_url,
 coalesce(b.canonical_case,CASE WHEN s.n=1 AND s.key_count<=1 THEN s.canonical_case END) AS canonical_case,
 CASE WHEN b.canonical_case IS NOT NULL THEN 'case:'||b.canonical_case
 WHEN s.n=1 AND s.key_count<=1 THEN 'case:'||s.canonical_case
 WHEN b.original_key IS NOT NULL THEN 'original:'||b.original_key
 WHEN b.signature IS NOT NULL AND s.n=0 AND s.key_count=0 THEN 'exact:'||b.signature
 ELSE 'source:'||b.source_system||':'||b.source_id END AS history_key
 FROM keyed b LEFT JOIN signatures s USING(signature);
REVOKE ALL ON sjm_ops.radar_history_identity_v1 FROM PUBLIC,anon,authenticated;
CREATE OR REPLACE VIEW sjm_ops.radar_history_consolidated_v1 WITH (security_invoker=true) AS
WITH ranked AS (
 SELECT i.*,row_number() OVER(PARTITION BY history_key ORDER BY CASE source_system WHEN 'cases' THEN 0 WHEN 'application_pipeline' THEN 1 WHEN 'airtable_opportunities' THEN 2 ELSE 3 END,last_changed_at DESC NULLS LAST,source_system,source_id) AS rn
 FROM sjm_ops.radar_history_identity_v1 i
), stats AS (
 SELECT history_key,count(*) AS references_count,count(DISTINCT source_system) AS source_count,array_agg(DISTINCT source_system ORDER BY source_system) AS sources,
 max(last_changed_at) AS updated_at,bool_or(source_system='official_application_receipts') AS receipt_reference,
 bool_or(raw_status IN ('application_sent','Postulación enviada con acuse')) AS declared_application,
 count(DISTINCT resolved_radar) FILTER(WHERE resolved_radar IS NOT NULL) AS radar_count
 FROM ranked GROUP BY history_key
)
SELECT r.history_key,r.canonical_case,r.resolved_radar,r.organization,r.opportunity,r.raw_status,r.review_stage,r.verification_level,s.updated_at,s.references_count,s.source_count,s.sources,s.receipt_reference,s.declared_application,s.radar_count,
 CASE WHEN s.receipt_reference THEN 'acuse_oficial_referenciado'
 WHEN s.declared_application THEN 'envio_declarado_por_verificar'
 WHEN r.raw_status IN ('approved') THEN 'aprobado_registrado'
 WHEN r.review_stage='archivado' OR r.raw_status IN ('rejected','paused','closed','No elegible','Archivada') THEN 'historico_archivado'
 WHEN r.raw_status IN ('query_sent','Consulta enviada') THEN 'consulta_enviada'
 WHEN r.review_stage='en_seguimiento' THEN 'respuesta_o_seguimiento'
 ELSE 'pendiente_o_investigacion' END AS history_status
 FROM ranked r JOIN stats s USING(history_key) WHERE r.rn=1;
REVOKE ALL ON sjm_ops.radar_history_consolidated_v1 FROM PUBLIC,anon,authenticated;