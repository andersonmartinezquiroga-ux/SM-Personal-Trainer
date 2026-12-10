-- Execute with the proposed migration in the same transaction and roll back.
DO $smoke$
DECLARE owner_id uuid; report jsonb;
BEGIN
 SELECT id INTO STRICT owner_id FROM auth.users WHERE lower(email)='andersonmartinezquiroga@gmail.com' AND email_confirmed_at IS NOT NULL;
 IF has_function_privilege('anon','public.sjm_radar_command_report_v1()','EXECUTE') THEN RAISE EXCEPTION 'anon_grant'; END IF;
 PERFORM set_config('request.jwt.claims',json_build_object('sub','00000000-0000-4000-8000-000000000099','role','authenticated')::text,true);
 BEGIN
   PERFORM public.sjm_radar_command_report_v1();
   RAISE EXCEPTION 'unrelated_account_was_allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 PERFORM set_config('request.jwt.claims',json_build_object('sub',owner_id,'role','authenticated')::text,true);
 report:=public.sjm_radar_command_report_v1();
 IF jsonb_array_length(report->'radars')<>18 OR jsonb_array_length(report->'projects')<>5 OR
    report->'sent'<>'0'::jsonb OR
    (SELECT count(*) FROM jsonb_array_elements(report->'radars') j WHERE j->'regional_records'<>'null'::jsonb)<>6 OR
    (SELECT count(*) FROM jsonb_array_elements(report->'projects') j WHERE j->>'status'='not_connected')<>5
 THEN RAISE EXCEPTION 'unexpected_report'; END IF;
END $smoke$;
SELECT 'PASS: owner only; 18 activity rows; six regional record sources; five projects pending; no sends' AS test;
