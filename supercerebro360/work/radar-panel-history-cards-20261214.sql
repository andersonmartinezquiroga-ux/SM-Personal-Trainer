CREATE OR REPLACE VIEW sjm_ops.radar_panel_history_cards_v1 WITH (security_invoker=true) AS
WITH refs AS (
 SELECT i.history_key,i.source_system,i.source_id,i.resolved_radar,i.last_changed_at,
 r.next_action,r.deadline,r.payload,
 CASE
 WHEN lower(coalesce(r.payload->>'benefit_kind',r.payload->>'category','')) IN ('financial_prize','financiación') THEN 4
 WHEN lower(coalesce(r.payload->>'benefit_kind',r.payload->>'category','')) IN ('in_kind_equipment','computador') THEN 3
 WHEN lower(coalesce(r.payload->>'benefit_kind',r.payload->>'category','')) IN ('startup_infrastructure') THEN 6
 WHEN lower(coalesce(r.payload->>'benefit_kind',r.payload->>'category','')) IN ('partnership','alianzas') THEN 7
 WHEN coalesce(i.canonical_case,i.source_id) ~* '(^|:)(employment|empleo|job)(:|[-_])' OR coalesce(i.canonical_case,i.source_id) ~* '^job-' THEN 1
 WHEN coalesce(i.canonical_case,i.source_id) ~* '^radar7:' THEN 2
 WHEN coalesce(i.canonical_case,i.source_id) ~* '(sponsor|patrocin)' THEN 5
 WHEN coalesce(i.canonical_case,i.source_id) ~* '(incubat|accelerat|incubac|mentor)' THEN 6
 WHEN coalesce(i.canonical_case,i.source_id) ~* '(donation|donacion|donación|equipment|computador|gpu)' THEN 3
 WHEN coalesce(i.canonical_case,i.source_id) ~* '(^funding:|:funding:)' THEN 4
 WHEN coalesce(i.canonical_case,i.source_id) ~* '(online-coach|online-fitness|founding-coach|personal-train|coach-network|fitness-online|spanish-online-coach|trainer-online)' THEN 2
 END AS slot
 FROM sjm_ops.radar_history_identity_v1 i JOIN sjm_ops.control360_radar_resolved_v3 r USING(source_system,source_id)
), location AS (
 SELECT history_key,CASE WHEN count(DISTINCT resolved_radar) FILTER(WHERE resolved_radar BETWEEN 1 AND 6)=1 THEN min(resolved_radar) FILTER(WHERE resolved_radar BETWEEN 1 AND 6) END AS region,
 CASE WHEN count(DISTINCT slot)=1 THEN min(slot) END AS slot,
 (array_agg(nullif(trim(next_action),'') ORDER BY (source_system='cases') DESC,last_changed_at DESC NULLS LAST,source_id) FILTER(WHERE nullif(trim(next_action),'') IS NOT NULL))[1] AS next_step,
 (array_agg(nullif(trim(coalesce(payload->>'benefit',payload->>'pay')),'') ORDER BY last_changed_at DESC NULLS LAST,source_id) FILTER(WHERE nullif(trim(coalesce(payload->>'benefit',payload->>'pay')),'') IS NOT NULL))[1] AS offer,
 (array_agg(nullif(trim(payload->>'country'),'') ORDER BY last_changed_at DESC NULLS LAST,source_id) FILTER(WHERE nullif(trim(payload->>'country'),'') IS NOT NULL))[1] AS place,
 (array_agg(deadline ORDER BY (source_system='cases') DESC,last_changed_at DESC NULLS LAST,source_id) FILTER(WHERE deadline ~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}([T ].*)?$' AND pg_input_is_valid(deadline,'timestamp with time zone')))[1] AS deadline
 FROM refs GROUP BY history_key
)
SELECT h.history_key, l.region, CASE WHEN l.region IS NOT NULL THEN l.slot END AS slot,h.organization AS entity,h.opportunity AS title,h.raw_status AS status,h.history_status AS category,h.verification_level AS verification,h.updated_at AS updated,
 coalesce(c.due_at,CASE WHEN l.deadline IS NOT NULL THEN CASE WHEN length(l.deadline)=10 THEN (l.deadline::date+1)::timestamp AT TIME ZONE 'America/Bogota' ELSE l.deadline::timestamptz END END) AS due,
 CASE WHEN length(l.place)<=80 AND l.place !~* '(@|https?://)' THEN l.place END AS place,
 CASE WHEN l.offer !~* '(pass(word|code)|contraseña|credencial|otp|api[ _-]?key|token|https?://|[[:alnum:]._%+-]+@[[:alnum:].-]+)' THEN left(l.offer,180) END AS offer,
 CASE WHEN coalesce(nullif(c.next_action,''),l.next_step) !~* '(pass(word|code)|contraseña|credencial|otp|api[ _-]?key|token|[[:alnum:]._%+-]+@[[:alnum:].-]+)' THEN left(regexp_replace(coalesce(nullif(c.next_action,''),l.next_step),'[[:space:]]+',' ','g'),500) END AS next_step,
 h.receipt_reference,h.declared_application,h.references_count,h.canonical_case IS NOT NULL AS linked,
 (h.raw_status IN ('paused','rejected','closed','No elegible','Archivada','rejected_or_ineligible') OR h.review_stage='archivado') AS archived
 FROM sjm_ops.radar_history_consolidated_v1 h JOIN location l USING(history_key)
 LEFT JOIN sjm_ops.cases c ON c.case_key=h.canonical_case;
REVOKE ALL ON sjm_ops.radar_panel_history_cards_v1 FROM PUBLIC,anon,authenticated;
CREATE OR REPLACE FUNCTION public.sjm_radar_panel_history_v1() RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $fn$
DECLARE result jsonb;
BEGIN
 PERFORM public.sjm_radar_command_report_v2();
 IF auth.uid() IS NULL OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid() AND s.id::text=auth.jwt()->>'session_id' AND (s.not_after IS NULL OR s.not_after>now())) THEN RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501'; END IF;
 SELECT jsonb_build_object('ok',true,'total',count(*),'items',coalesce(jsonb_agg(to_jsonb(t) ORDER BY updated DESC NULLS LAST,history_key),'[]'::jsonb)) INTO result
 FROM (SELECT history_key,region,slot,left(entity,200) entity,left(title,250) title,status,category,verification,updated,due,place,offer,next_step,receipt_reference,declared_application,references_count,linked,archived FROM sjm_ops.radar_panel_history_cards_v1) t;
 RETURN result;
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_radar_panel_history_v1() FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_panel_history_v1() TO authenticated;