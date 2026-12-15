CREATE OR REPLACE FUNCTION public.sjm_radar_source_archive_v1(p_search text DEFAULT '', p_source text DEFAULT '', p_offset integer DEFAULT 0)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $fn$
DECLARE result jsonb; q text:=left(trim(coalesce(p_search,'')),120); src text:=left(trim(coalesce(p_source,'')),80); off integer:=greatest(0,least(coalesce(p_offset,0),100000));
BEGIN
 PERFORM public.sjm_radar_command_report_v2();
 IF auth.uid() IS NULL OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=auth.uid() AND s.id::text=auth.jwt()->>'session_id' AND (s.not_after IS NULL OR s.not_after>now())) THEN
  RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501';
 END IF;
 WITH archive AS MATERIALIZED (
  SELECT source_system,source_id,resolved_radar,organization,opportunity,raw_status,review_stage,verification_level,last_changed_at
  FROM sjm_ops.control360_radar_resolved_v3
 ), filtered AS MATERIALIZED (
  SELECT * FROM archive WHERE (src='' OR source_system=src)
    AND (q='' OR strpos(lower(concat_ws(' ',organization,opportunity,raw_status,review_stage)),lower(q))>0)
 ), page AS (
  SELECT * FROM filtered ORDER BY last_changed_at DESC NULLS LAST,source_system,source_id OFFSET off LIMIT 30
 )
 SELECT jsonb_build_object('ok',true,'total',(SELECT count(*) FROM archive),'matched',(SELECT count(*) FROM filtered),'offset',off,'pageSize',30,
 'sources',(SELECT coalesce(jsonb_agg(jsonb_build_object('source',source_system,'count',n) ORDER BY source_system),'[]'::jsonb) FROM (SELECT source_system,count(*) n FROM archive GROUP BY source_system) s),
 'items',(SELECT coalesce(jsonb_agg(jsonb_build_object('source',source_system,'region',resolved_radar,'entity',left(coalesce(organization,'Sin entidad'),150),'title',left(coalesce(opportunity,'Sin título'),180),'status',left(coalesce(raw_status,'Sin estado'),100),'stage',left(coalesce(review_stage,'Sin etapa'),100),'verification',left(coalesce(verification_level,'Sin verificación'),100),'updated',last_changed_at) ORDER BY last_changed_at DESC NULLS LAST,source_system,source_id),'[]'::jsonb) FROM page)) INTO result;
 RETURN result;
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_radar_source_archive_v1(text,text,integer) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_radar_source_archive_v1(text,text,integer) TO authenticated;