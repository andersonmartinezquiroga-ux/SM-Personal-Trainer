CREATE OR REPLACE FUNCTION public.sjm_radar_history_consolidated_v1(p_search text DEFAULT '',p_status text DEFAULT '',p_radar integer DEFAULT 0,p_offset integer DEFAULT 0)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $fn$
DECLARE result jsonb; q text:=left(trim(coalesce(p_search,'')),120); st text:=left(trim(coalesce(p_status,'')),80); rg integer:=coalesce(p_radar,0); off integer:=greatest(0,least(coalesce(p_offset,0),100000));
BEGIN
 PERFORM public.sjm_radar_command_report_v2();
 IF auth.uid() IS NULL OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid() AND s.id::text=auth.jwt()->>'session_id' AND (s.not_after IS NULL OR s.not_after>now())) THEN
 RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501'; END IF;
 WITH archive AS MATERIALIZED (SELECT * FROM sjm_ops.radar_history_consolidated_v1),
 filtered AS MATERIALIZED (
 SELECT * FROM archive WHERE (st='' OR history_status=st) AND (rg=0 OR resolved_radar=rg)
 AND (q='' OR strpos(lower(concat_ws(' ',organization,opportunity,raw_status,history_status)),lower(q))>0)
 ), page AS (SELECT * FROM filtered ORDER BY updated_at DESC NULLS LAST,history_key OFFSET off LIMIT 30)
 SELECT jsonb_build_object('ok',true,'total',(SELECT count(*) FROM archive),'matched',(SELECT count(*) FROM filtered),
 'references',(SELECT coalesce(sum(references_count),0) FROM archive),'unlinked',(SELECT count(*) FROM archive WHERE canonical_case IS NULL),
 'offset',off,'pageSize',30,
 'statuses',(SELECT coalesce(jsonb_agg(jsonb_build_object('status',history_status,'count',n) ORDER BY history_status),'[]'::jsonb) FROM (SELECT history_status,count(*) n FROM archive GROUP BY 1) s),
 'items',(SELECT coalesce(jsonb_agg(jsonb_build_object('entity',left(coalesce(organization,'Sin entidad'),200),'title',left(coalesce(opportunity,'Sin título'),250),'region',resolved_radar,'status',raw_status,'category',history_status,'stage',review_stage,'verification',verification_level,'updated',updated_at,'references',references_count,'sources',sources,'linked',canonical_case IS NOT NULL,'receiptReference',receipt_reference) ORDER BY updated_at DESC NULLS LAST,history_key),'[]'::jsonb) FROM page)) INTO result;
 RETURN result;
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_radar_history_consolidated_v1(text,text,integer,integer) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_history_consolidated_v1(text,text,integer,integer) TO authenticated;