CREATE OR REPLACE VIEW sjm_ops.radar_history_cards_v1 WITH (security_invoker=true) AS
WITH evidence AS (
 SELECT i.history_key,i.source_system,i.source_id,i.resolved_radar,i.last_changed_at,
 CASE
 WHEN lower(coalesce(r.payload->>'benefit_kind',''))='in_kind_equipment' OR lower(coalesce(r.payload->>'category',''))='computador' THEN 3
 WHEN lower(coalesce(r.payload->>'benefit_kind',''))='financial_prize' OR lower(coalesce(r.payload->>'category',''))='financiación' THEN 4
 WHEN lower(coalesce(r.payload->>'benefit_kind',''))='partnership' OR lower(coalesce(r.payload->>'category',''))='alianzas' THEN 7
 WHEN lower(coalesce(r.payload->>'benefit_kind',''))='startup_infrastructure' THEN 6
 WHEN i.canonical_case ~ '^radar7:' THEN 2
 WHEN i.canonical_case ~ '^radar(8|9):' OR i.canonical_case ~ '^job-' OR i.canonical_case ~ ':employment:' OR i.canonical_case ~ ':usa:meridial-' OR i.canonical_case ~ ':usca:meridial-' THEN 1
 WHEN i.canonical_case ~ '^radar(11|12):' THEN 3
 WHEN i.canonical_case ~ '^radar13:' THEN 4
 WHEN i.canonical_case ~ '^radar14:' THEN 5
 WHEN i.canonical_case ~ '^radar16:' THEN 6
 WHEN i.canonical_case ~ '^radar(17|18):' THEN 7
 WHEN coalesce(i.canonical_case,'') ~ ':commercial:' AND lower(i.opportunity) ~ '(entrenador|entrenamiento|personal train|fitness coach|coach online|clases online)' THEN 2
 ELSE NULL END AS slot_candidate,
 nullif(trim(r.next_action),'') AS next_step,
 nullif(trim(coalesce(r.payload->>'benefit',r.payload->>'pay')),'') AS offer,
 CASE WHEN jsonb_typeof(r.payload->'country')='string' THEN nullif(trim(r.payload->>'country'),'') END AS place,
 CASE WHEN r.deadline ~ '^20[0-9]{2}-[0-9]{2}-[0-9]{2}$' AND pg_input_is_valid(r.deadline,'date') THEN ((r.deadline::date+1)::timestamp at time zone 'America/Bogota') END AS due
 FROM sjm_ops.radar_history_identity_v1 i JOIN sjm_ops.control360_radar_resolved_v3 r USING(source_system,source_id)
), metadata AS (
 SELECT history_key,
 CASE WHEN count(DISTINCT resolved_radar) FILTER(WHERE resolved_radar BETWEEN 1 AND 6)=1 THEN min(resolved_radar) FILTER(WHERE resolved_radar BETWEEN 1 AND 6) END AS region,
 CASE WHEN count(DISTINCT slot_candidate)=1 THEN min(slot_candidate) END AS slot,
 (array_agg(next_step ORDER BY (source_system='cases') DESC,last_changed_at DESC NULLS LAST) FILTER(WHERE next_step IS NOT NULL))[1] AS next_step,
 (array_agg(offer ORDER BY last_changed_at DESC NULLS LAST) FILTER(WHERE offer IS NOT NULL))[1] AS offer,
 (array_agg(place ORDER BY last_changed_at DESC NULLS LAST) FILTER(WHERE place IS NOT NULL))[1] AS place,
 (array_agg(due ORDER BY last_changed_at DESC NULLS LAST) FILTER(WHERE due IS NOT NULL))[1] AS due
 FROM evidence GROUP BY history_key
)
SELECT h.history_key,h.organization AS entity,h.opportunity AS title,m.region,m.slot,h.raw_status AS status,h.history_status,h.updated_at AS updated,
 h.references_count AS references_count,h.canonical_case IS NOT NULL AS linked,h.receipt_reference,
 CASE WHEN h.receipt_reference THEN 'acuse_referenciado_en_base' ELSE h.verification_level END AS verification,
 CASE WHEN coalesce(c.next_action,m.next_step) !~* '(pass(word|code)|contraseña|credencial|otp|api[ _-]?key|token)' THEN left(regexp_replace(regexp_replace(coalesce(c.next_action,m.next_step),'https?://[^[:space:]]+','[enlace registrado]','gi'),'[[:alnum:]._%+-]+@[[:alnum:].-]+','[correo registrado]','g'),350) END AS next_step,
 CASE WHEN m.offer !~* '(@|https?://|password|contraseña|token)' THEN left(m.offer,150) END AS offer,
 CASE WHEN length(m.place)<=100 AND m.place !~* '(@|https?://)' THEN m.place END AS place,
 coalesce(c.due_at,m.due) AS due,
 h.history_status='historico_archivado' AS archived
 FROM sjm_ops.radar_history_consolidated_v1 h JOIN metadata m USING(history_key)
 LEFT JOIN sjm_ops.cases c ON c.case_key=h.canonical_case;
REVOKE ALL ON sjm_ops.radar_history_cards_v1 FROM PUBLIC,anon,authenticated;
CREATE OR REPLACE FUNCTION public.sjm_radar_cards_v1()
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $fn$
DECLARE result jsonb;
BEGIN
 PERFORM public.sjm_radar_command_report_v2();
 IF auth.uid() IS NULL OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid() AND s.id::text=auth.jwt()->>'session_id' AND (s.not_after IS NULL OR s.not_after>now())) THEN RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501'; END IF;
 SELECT jsonb_build_object('ok',true,'total',count(*),'items',coalesce(jsonb_agg(jsonb_build_object(
 'id',md5(history_key),'entity',left(entity,200),'title',left(title,250),'region',region,'slot',slot,'status',status,'history_status',history_status,'updated',updated,'references',references_count,'linked',linked,'verification',verification,'receipt',receipt_reference,'next_step',next_step,'offer',offer,'place',place,'due',due,'archived',archived) ORDER BY updated DESC NULLS LAST,history_key),'[]'::jsonb)) INTO result FROM sjm_ops.radar_history_cards_v1;
 RETURN result;
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_radar_cards_v1() FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_cards_v1() TO authenticated;