CREATE OR REPLACE FUNCTION public.sjm_radar_command_owner_v1(p_action text DEFAULT 'list',p_instruction text DEFAULT '',p_request_key text DEFAULT '')
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $fn$
DECLARE result jsonb; k text; prior text;
BEGIN
 PERFORM public.sjm_radar_command_report_v2();
 IF auth.uid() IS NULL OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid() AND s.id::text=auth.jwt()->>'session_id' AND (s.not_after IS NULL OR s.not_after>now())) THEN RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501'; END IF;
 IF p_action='submit' THEN
  IF p_request_key !~ '^[0-9a-f-]{36}$' OR length(trim(coalesce(p_instruction,''))) NOT BETWEEN 3 AND 1000 THEN RAISE EXCEPTION 'invalid_command'; END IF;
  k:='radar-panel:'||auth.uid()::text||':'||p_request_key;
  SELECT instruction INTO prior FROM sjm_ops.command_jobs WHERE request_key=k;
  IF FOUND AND prior<>p_instruction THEN RAISE EXCEPTION 'request_key_conflict'; END IF;
  RETURN sjm_ops.submit_command(p_instruction,k);
 ELSIF p_action='list' THEN
  SELECT jsonb_build_object('ok',true,'items',coalesce(jsonb_agg(jsonb_build_object('id',id,'instruction',left(instruction,1000),'status',status,'intent',intent,'requested',requested_at,'finished',finished_at,'hasEvidence',evidence IS NOT NULL,'result',CASE WHEN status='completed' AND action_code IN ('status_report','projects_report','organize_tasks','public_source_check') THEN result END) ORDER BY requested_at DESC),'[]'::jsonb)) INTO result
  FROM (SELECT * FROM sjm_ops.command_jobs WHERE request_key LIKE 'radar-panel:'||auth.uid()::text||':%' ORDER BY requested_at DESC LIMIT 30) j;
  RETURN result;
 ELSE RAISE EXCEPTION 'invalid_action'; END IF;
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_radar_command_owner_v1(text,text,text) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_command_owner_v1(text,text,text) TO authenticated;
CREATE OR REPLACE FUNCTION public.sjm_radar_good_news_v1()
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $fn$
DECLARE result jsonb;
BEGIN
 PERFORM public.sjm_radar_command_report_v2();
 IF auth.uid() IS NULL OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid() AND s.id::text=auth.jwt()->>'session_id' AND (s.not_after IS NULL OR s.not_after>now())) THEN RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501'; END IF;
 WITH receipts AS (
 SELECT DISTINCT ON (r.case_key) r.case_key,c.entity,c.program,r.received_at,r.receipt_origin,c.status
 FROM sjm_ops.official_application_receipts_v1 r JOIN sjm_ops.cases c USING(case_key)
 WHERE r.receipt_origin IN ('verified_employer_email','site_confirmation') ORDER BY r.case_key,r.received_at DESC NULLS LAST
 ), approved AS (SELECT entity,program,updated_at FROM sjm_ops.cases WHERE status='approved')
 SELECT jsonb_build_object('ok',true,'receipts',coalesce((SELECT jsonb_agg(jsonb_build_object('entity',left(entity,150),'title',left(program,200),'date',received_at,'origin',receipt_origin,'status',status) ORDER BY received_at DESC NULLS LAST) FROM receipts),'[]'::jsonb),'approved',coalesce((SELECT jsonb_agg(jsonb_build_object('entity',left(entity,150),'title',left(program,200),'date',updated_at) ORDER BY updated_at DESC) FROM approved),'[]'::jsonb)) INTO result;
 RETURN result;
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_radar_good_news_v1() FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_good_news_v1() TO authenticated;