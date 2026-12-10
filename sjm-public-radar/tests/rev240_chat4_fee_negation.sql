-- PostgreSQL regression tests for the isolated Rev240 Chat4 candidate.
-- Run only against an ephemeral PostgreSQL database. No production connection.

DO $test_roles$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        EXECUTE 'CREATE ROLE anon';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        EXECUTE 'CREATE ROLE authenticated';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        EXECUTE 'CREATE ROLE service_role';
    END IF;
END
$test_roles$;

DO $fee_negation_tests$
DECLARE
    failed_count integer;
    failed_cases text;
    r record;
BEGIN
    WITH cases(label, description, expected_fee) AS (
        VALUES
        ('no_registration_fee', 'No registration fee.', 'fee_not_established'),
        ('no_fee_to_apply', 'No fee to apply.', 'fee_not_established'),
        ('without_an_application_fee', 'Without an application fee.', 'fee_not_established'),
        ('spanish_sin_cuota', 'Sin cuota de inscripción.', 'fee_not_established'),
        ('spanish_sin_tarifa', 'Sin tarifa de postulación.', 'fee_not_established'),
        ('spanish_no_se_cobra', 'No se cobra cuota de inscripción.', 'fee_not_established'),
        ('positive_registration_fee', 'A registration fee is required.', 'fee_mentioned_review_required'),
        ('positive_processing_fee', 'A processing fee applies.', 'fee_mentioned_review_required'),
        ('positive_upfront_fee', 'An upfront fee is required.', 'fee_mentioned_review_required'),
        ('negative_then_positive_but', 'No registration fee, but a processing fee applies.', 'fee_mentioned_review_required'),
        ('negative_then_positive_semicolon', 'No registration fee; processing fee applies.', 'fee_mentioned_review_required'),
        ('negative_then_positive_comma', 'No registration fee, processing fee applies.', 'fee_mentioned_review_required'),
        ('negative_and_positive', 'No registration fee and processing fee applies.', 'fee_mentioned_review_required'),
        ('negative_and_negative', 'No registration fee and no processing fee.', 'fee_not_established'),
        ('negative_or_list', 'No registration fee or application fee.', 'fee_not_established'),
        ('negative_or_list_comma', 'No registration fee, or application fee.', 'fee_not_established'),
        ('negative_nor_list', 'No registration fee, nor application fee.', 'fee_not_established'),
        ('negative_ni_list', 'Sin cuota de inscripción, ni tarifa de postulación.', 'fee_not_established'),
        ('no_application_or_registration_fee', 'No application or registration fee is required.', 'fee_not_established'),
        ('no_application_registration_or_processing_fee', 'No application, registration, or processing fee is charged.', 'fee_not_established'),
        ('no_registration_or_application_fees', 'No registration fees or application fees apply.', 'fee_not_established'),
        ('no_registration_fee_comma_processing_positive', 'No registration fee, processing fee applies.', 'fee_mentioned_review_required'),
        ('no_application_or_registration_but_membership_positive', 'No application or registration fee, but a membership fee applies.', 'fee_mentioned_review_required'),
        ('positive_plural_application_fees', 'Application fees are required.', 'fee_mentioned_review_required'),
        ('positive_plural_registration_fees', 'Registration fees apply.', 'fee_mentioned_review_required'),
        ('plural_registration_fees_negated', 'Registration fees are not required.', 'fee_not_established'),
        ('suffix_not_required', 'The registration fee is not required.', 'fee_not_established'),
        ('suffix_waived', 'The application fee is waived.', 'fee_not_established'),
        ('not_required_to_pay', 'You are not required to pay the registration fee.', 'fee_not_established'),
        ('spanish_negated_suffix', 'La cuota de inscripción no es obligatoria.', 'fee_not_established'),
        ('spanish_negative_then_positive', 'Sin cuota de inscripción, pero tarifa de postulación obligatoria.', 'fee_mentioned_review_required'),
        ('separate_sentence_positive', 'No registration fee. A processing fee is mandatory.', 'fee_mentioned_review_required'),
        ('unknown', 'Terms available on request.', 'fee_not_established'),
        ('null_description', NULL, 'fee_not_established')
    )
    SELECT
        count(*) FILTER (WHERE actual.fee_signal IS DISTINCT FROM c.expected_fee),
        string_agg(
            c.label || ': expected=' || c.expected_fee ||
            ', actual=' || coalesce(actual.fee_signal, '<null>'),
            '; ' ORDER BY c.label
        ) FILTER (WHERE actual.fee_signal IS DISTINCT FROM c.expected_fee)
    INTO failed_count, failed_cases
    FROM cases c
    CROSS JOIN LATERAL sjm_ops.radar_mundial_filter_signals_v2(
        'global_remote', 'Trainer', c.description
    ) actual;

    IF failed_count <> 0 THEN
        RAISE EXCEPTION 'fee negation regression failed (%): %', failed_count, failed_cases;
    END IF;

    SELECT * INTO STRICT r
    FROM sjm_ops.radar_mundial_filter_signals_v2(
        'global_remote', 'Spanish trainer', 'No registration fee.'
    );
    IF r.location_signal <> 'global_remote'
       OR r.work_language_signal <> 'spanish_role_mentioned_work_language_unconfirmed'
       OR r.fee_signal <> 'fee_not_established'
       OR r.special_consent_signal <> 'consent_requirements_unconfirmed'
       OR r.profile_signal <> 'profile_unconfirmed'
       OR r.review_state <> 'eligibility_review_required' THEN
        RAISE EXCEPTION 'non-fee signals changed unexpectedly: %', row_to_json(r);
    END IF;

    SELECT * INTO STRICT r
    FROM sjm_ops.radar_mundial_filter_signals_v2(
        'other', 'Trainer',
        'US residents only; advanced English; processing fee; biometric data; 3 years of experience.'
    );
    IF r.location_signal <> 'country_restriction_mentioned'
       OR r.work_language_signal <> 'english_requirement_mentioned'
       OR r.fee_signal <> 'fee_mentioned_review_required'
       OR r.special_consent_signal <> 'special_consent_mentioned'
       OR r.profile_signal <> 'profile_requirement_mentioned'
       OR r.review_state <> 'location_review_required' THEN
        RAISE EXCEPTION 'positive signal preservation failed: %', row_to_json(r);
    END IF;

    SELECT * INTO STRICT r
    FROM sjm_ops.radar_mundial_filter_signals_v2(
        'global_remote', 'Coach',
        'No registration fee. Spanish. Certification required.'
    );
    IF r.fee_signal <> 'fee_not_established'
       OR r.work_language_signal <> 'spanish_role_mentioned_work_language_unconfirmed'
       OR r.profile_signal <> 'profile_requirement_mentioned'
       OR r.review_state <> 'eligibility_review_required' THEN
        RAISE EXCEPTION 'original Rev240 QA regression failed: %', row_to_json(r);
    END IF;

    SELECT * INTO STRICT r
    FROM sjm_ops.radar_mundial_filter_signals_v2(
        'unverified_country_scope',
        'Remote coach',
        'The notice does not specify country eligibility, working language, fees, consent terms, or required qualifications.'
    );
    IF r.location_signal <> 'other_or_unspecified'
       OR r.work_language_signal <> 'work_language_unconfirmed'
       OR r.fee_signal <> 'fee_not_established'
       OR r.special_consent_signal <> 'consent_requirements_unconfirmed'
       OR r.profile_signal <> 'profile_unconfirmed'
       OR r.review_state <> 'location_review_required' THEN
        RAISE EXCEPTION 'unknown country and unknown requirements must remain in review: %', row_to_json(r);
    END IF;

    SELECT * INTO STRICT r
    FROM sjm_ops.radar_mundial_filter_signals_v2(
        'global_remote',
        'Remote coach',
        'The official notice does not specify work language, fees, consent terms, or qualifications.'
    );
    IF r.location_signal <> 'global_remote'
       OR r.work_language_signal <> 'work_language_unconfirmed'
       OR r.fee_signal <> 'fee_not_established'
       OR r.special_consent_signal <> 'consent_requirements_unconfirmed'
       OR r.profile_signal <> 'profile_unconfirmed'
       OR r.review_state <> 'eligibility_review_required' THEN
        RAISE EXCEPTION 'unknown non-location requirements must remain in review: %', row_to_json(r);
    END IF;

    IF has_function_privilege('anon', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE')
       OR has_function_privilege('authenticated', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE')
       OR has_function_privilege('service_role', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE') THEN
        RAISE EXCEPTION 'function execution privilege leaked to API roles';
    END IF;
    IF NOT has_function_privilege('postgres', 'sjm_ops.radar_mundial_filter_signals_v2(text,text,text)', 'EXECUTE') THEN
        RAISE EXCEPTION 'function owner lost execution privilege';
    END IF;

    RAISE NOTICE 'PASS: 34 fee cases, 5 signal-contract checks including unknown-to-review, original Rev240 QA case, and 4 ACL checks';
END
$fee_negation_tests$;
