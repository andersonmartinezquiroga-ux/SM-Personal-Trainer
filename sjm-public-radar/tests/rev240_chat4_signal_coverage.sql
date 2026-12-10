-- Rev240 Chat4 — expanded non-fee signal coverage.
-- Runs only in the disposable PostgreSQL CI database.
-- These are review signals, never eligibility approvals.

DO $signal_coverage_tests$
DECLARE
    failed_count integer;
    failed_cases text;
BEGIN
    WITH cases(label, location_scope, title, description, expected_location, expected_language, expected_consent, expected_profile) AS (
        VALUES
        ('country_us_based', 'global_remote', 'Remote coach', 'Candidates must be based in the United States.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_right_to_work_canada', 'global_remote', 'Remote coach', 'Candidates must have the right to work in Canada.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_eu_location', 'global_remote', 'Remote coach', 'Only candidates currently located in the EU may apply.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_spanish_residents', 'global_remote', 'Entrenador remoto', 'Solo personas residentes en España.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_global_anywhere', 'global_remote', 'Remote coach', 'No country restrictions; candidates may work remotely from anywhere.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_unknown', 'unverified_country_scope', 'Remote coach', 'The notice does not specify where applicants must reside.', 'other_or_unspecified', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_worldwide_remote', 'other_or_unspecified', 'Sports Specialist', 'Applicants may contribute worldwide. Workplace type: Remote.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_worldwide_but_us_only', 'other_or_unspecified', 'Remote Sports Specialist', 'Applicants may contribute worldwide. Workplace type: Remote. US residents only.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_us_based_applicants', 'global_remote', 'Remote coach', 'US-based applicants only.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_must_be_located_singapore', 'global_remote', 'Remote coach', 'Must be located in Singapore.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_location_header_us', 'United States of America', 'Sports Specialist', 'Workplace type: Remote.', 'country_restriction_mentioned', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_location_header_colombia', 'Colombia', 'Remote coach', 'Workplace type: Remote.', 'colombia', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_legacy_colombia_explicit_scope', 'colombia_explicit', 'Remote coach', 'Workplace type: Remote.', 'colombia_explicit', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('country_location_header_worldwide_remote', 'World Wide - Remote', 'Remote coach', 'Workplace type: Remote.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_professional_proficiency', 'global_remote', 'Remote coach', 'Professional working proficiency in English is required.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_b2', 'global_remote', 'Remote coach', 'English B2 or higher required.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_written_spoken', 'global_remote', 'Remote coach', 'Excellent written and spoken English.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_proficient_in_english', 'global_remote', 'Remote coach', 'Proficient in English at a professional level.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_upper_intermediate', 'global_remote', 'Remote coach', 'Upper-intermediate English required.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_fluent_english_optional', 'global_remote', 'Remote coach', 'Fluent in English is a plus, but not required.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_professional_english_preferred', 'global_remote', 'Remote coach', 'Professional working proficiency in English is preferred, not mandatory.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_no_english_required', 'global_remote', 'Spanish contributor', 'No English required; Spanish only.', 'global_remote', 'spanish_role_mentioned_work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_required_after_optional', 'global_remote', 'Remote coach', 'Fluent in English is a plus, but professional working proficiency in English is required for meetings.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_communication_duty', 'global_remote', 'Spanish linguist', 'Native-level fluency in Spanish is required. Communicate effectively and respond promptly in English.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_working_language', 'global_remote', 'Remote coach', 'English is the working language for this project.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('language_spanish_not_english_required', 'global_remote', 'Spanish trainer', 'English is not required; Spanish is preferred.', 'global_remote', 'spanish_role_mentioned_work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('consent_voice_recording', 'global_remote', 'Research participant', 'Consent to voice recording is required.', 'global_remote', 'work_language_unconfirmed', 'special_consent_mentioned', 'profile_unconfirmed'),
        ('consent_personal_data', 'global_remote', 'Research participant', 'Consent to process personal data is required.', 'global_remote', 'work_language_unconfirmed', 'special_consent_mentioned', 'profile_unconfirmed'),
        ('consent_biometric_information', 'global_remote', 'Research participant', 'Biometric information will be collected.', 'global_remote', 'work_language_unconfirmed', 'special_consent_mentioned', 'profile_unconfirmed'),
        ('consent_participant_release', 'global_remote', 'Research participant', 'A participant release must be signed before recording.', 'global_remote', 'work_language_unconfirmed', 'special_consent_mentioned', 'profile_unconfirmed'),
        ('consent_form', 'global_remote', 'Research participant', 'A consent form is required before the study begins.', 'global_remote', 'work_language_unconfirmed', 'special_consent_mentioned', 'profile_unconfirmed'),
        ('consent_privacy_policy_only', 'global_remote', 'Remote coach', 'A privacy policy is available for review.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('profile_university_degree', 'global_remote', 'Remote coach', 'A university degree in exercise science is required.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('profile_spelled_years', 'global_remote', 'Remote coach', 'At least two years of coaching experience.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('profile_cpr_certification', 'global_remote', 'Fitness instructor', 'CPR/AED certification required.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('profile_trainer_qualification', 'global_remote', 'Personal trainer', 'Must hold an accredited personal trainer qualification.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('profile_certified_personal_trainer', 'global_remote', 'Personal trainer', 'Certified personal trainer required.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('profile_years_apostrophe', 'global_remote', 'Coach', 'Two years'' experience in coaching.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('profile_unknown', 'global_remote', 'Remote coach', 'No qualifications or experience are specified in the notice.', 'global_remote', 'work_language_unconfirmed', 'consent_requirements_unconfirmed', 'profile_unconfirmed'),
        ('live_welocalize_linguist_excerpt', 'global_remote', 'English to Spanish (Latin America) Linguists for Patent', 'Native-level fluency of Spanish. Communicate effectively and respond promptly in English. Minimum two years'' experience translating and reviewing content in patent fields.', 'global_remote', 'english_requirement_mentioned', 'consent_requirements_unconfirmed', 'profile_requirement_mentioned'),
        ('live_spanish_multimodal_excerpt', 'global_remote', 'Spanish (Latin America) Language Data Contributor (Multimodal)', 'A degree in Spanish language, linguistics, or a closely related field is ideal. The project includes recordings of your voice and participant consent agreements.', 'global_remote', 'spanish_role_mentioned_work_language_unconfirmed', 'special_consent_mentioned', 'profile_requirement_mentioned')
    ),
    actual AS (
        SELECT c.label, c.expected_location, c.expected_language, c.expected_consent, c.expected_profile,
               s.location_signal, s.work_language_signal, s.special_consent_signal, s.profile_signal
        FROM cases c
        CROSS JOIN LATERAL sjm_ops.radar_mundial_filter_signals_v2(
            c.location_scope, c.title, c.description
        ) s
    )
    SELECT
        count(*) FILTER (
            WHERE location_signal IS DISTINCT FROM expected_location
               OR work_language_signal IS DISTINCT FROM expected_language
               OR special_consent_signal IS DISTINCT FROM expected_consent
               OR profile_signal IS DISTINCT FROM expected_profile
        ),
        string_agg(
            label || ': location=' || coalesce(location_signal,'<null>') ||
            ', language=' || coalesce(work_language_signal,'<null>') ||
            ', consent=' || coalesce(special_consent_signal,'<null>') ||
            ', profile=' || coalesce(profile_signal,'<null>'),
            E'\n' ORDER BY label
        ) FILTER (
            WHERE location_signal IS DISTINCT FROM expected_location
               OR work_language_signal IS DISTINCT FROM expected_language
               OR special_consent_signal IS DISTINCT FROM expected_consent
               OR profile_signal IS DISTINCT FROM expected_profile
        )
    INTO failed_count, failed_cases
    FROM actual;

    IF failed_count <> 0 THEN
        RAISE EXCEPTION 'non-fee signal coverage failed (%): %', failed_count, failed_cases;
    END IF;

    RAISE NOTICE 'PASS: 41 non-fee signal cases across country, language, consent and profile';
END
$signal_coverage_tests$;
