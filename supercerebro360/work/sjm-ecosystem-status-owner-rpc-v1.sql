CREATE OR REPLACE FUNCTION public.sjm_ecosystem_status_v1()
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $fn$
BEGIN
 -- Reuse both established owner checks; require a live session, not a supplied email.
 PERFORM public.sjm_radar_command_report_v2();
 PERFORM public.sjm_c360_mobile_read_v1();
 RETURN sjm_ops.sjm_ecosystem_status_v1();
END
$fn$;
REVOKE ALL ON FUNCTION public.sjm_ecosystem_status_v1() FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.sjm_ecosystem_status_v1() TO authenticated;