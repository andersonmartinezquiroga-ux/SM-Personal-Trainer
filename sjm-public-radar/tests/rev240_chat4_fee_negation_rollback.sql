-- Smoke test for rollback on ephemeral PostgreSQL only.
DO $rollback_tests$
DECLARE
    r record;
BEGIN
    SELECT * INTO STRICT r
    FROM sjm_ops.radar_mundial_filter_signals_v2(
        'global_remote', 'Coach',
        'No registration fee. Spanish. Certification required.'
    );

    IF r.location_signal <> 'global_remote'
       OR r.work_language_signal <> 'spanish_role_mentioned_work_language_unconfirmed'
       OR r.fee_signal <> 'fee_mentioned_review_required'
       OR r.special_consent_signal <> 'consent_requirements_unconfirmed'
       OR r.profile_signal <> 'profile_requirement_mentioned'
       OR r.review_state <> 'eligibility_review_required' THEN
        RAISE EXCEPTION 'original Rev240 filter was not restored: %', row_to_json(r);
    END IF;

    IF has_function_privilege('anon', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE')
       OR has_function_privilege('authenticated', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE')
       OR has_function_privilege('service_role', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE') THEN
        RAISE EXCEPTION 'rollback widened function execution privileges';
    END IF;

    RAISE NOTICE 'PASS: original Rev240 function restored; original fee false-positive reproduced; API-role ACL remains restricted';
END
$rollback_tests$;
