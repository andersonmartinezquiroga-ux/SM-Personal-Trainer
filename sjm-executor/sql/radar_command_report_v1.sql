-- Read-only aggregate for the independent Radar Mundial interface.
-- No access to case text, identities, links, or write-capable operations.
CREATE OR REPLACE FUNCTION public.sjm_radar_command_report_v1()
RETURNS jsonb
LANGUAGE plpgsql
STABLE SECURITY DEFINER
SET search_path TO ''
AS $report$
DECLARE response jsonb;
BEGIN
 IF auth.uid() IS NULL OR NOT EXISTS (
   SELECT 1 FROM auth.users u
   WHERE u.id=auth.uid() AND u.email_confirmed_at IS NOT NULL
     AND lower(u.email)='andersonmartinezquiroga@gmail.com'
 ) THEN
   RAISE EXCEPTION 'owner_session_required' USING ERRCODE='42501';
 END IF;
 WITH activity AS (
   SELECT radar_id,max(last_evidence_at) AS last_evidence
   FROM sjm_ops.mando18_respaldo_v1
   WHERE worker_kind='radar' AND radar_id BETWEEN 1 AND 18 GROUP BY radar_id
 ), regional AS (
   SELECT resolved_radar,count(*) AS records
   FROM sjm_ops.control360_radar_resolved_v3
   WHERE resolved_radar BETWEEN 1 AND 6 GROUP BY resolved_radar
 ), report AS (
   SELECT n.id AS radar_id, a.radar_id IS NOT NULL AS activity_source_present,
          a.last_evidence AS last_source_evidence_at,
          CASE WHEN n.id<=6 THEN coalesce(r.records,0) ELSE NULL END AS regional_records
   FROM generate_series(1,18) n(id)
   LEFT JOIN activity a ON a.radar_id=n.id
   LEFT JOIN regional r ON r.resolved_radar=n.id
 )
 SELECT jsonb_build_object(
    'ok',true,'readOnly',true,'sent',0,'checkedAt',now(),
    'radars',jsonb_agg(to_jsonb(report) ORDER BY radar_id),
    'projects',jsonb_build_array(
      jsonb_build_object('name','Supercerebro','status','not_connected'),
      jsonb_build_object('name','Iglesia','status','not_connected'),
      jsonb_build_object('name','IA 360','status','not_connected'),
      jsonb_build_object('name','Marketing','status','not_connected'),
      jsonb_build_object('name','Traductor','status','not_connected')
    )
 ) INTO response FROM report;
 RETURN response;
END
$report$;
REVOKE ALL ON FUNCTION public.sjm_radar_command_report_v1()
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.sjm_radar_command_report_v1() TO authenticated;
