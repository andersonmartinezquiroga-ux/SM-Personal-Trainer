-- Rollback for the isolated Rev240 Chat4 fee-negation candidate.
-- Restores ONLY the original filter function from authoritative migration
-- 20261210024325 / radar_mundial_revision240_filter_profile_v2.
-- Source migration SQL MD5: 5cae46afbdef3abd2aec62db63dea1d0
-- This intentionally restores the original false-positive fee classification.
-- It does not reverse any triage rows, stages, dispatches, schedules, or submissions.
-- Apply only to an ephemeral test database, or after an approved deployment
-- if a separately authorized rollback is required.

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_filter_signals_v2(p_location_scope text,p_title text,p_description text)
RETURNS TABLE(location_signal text,work_language_signal text,fee_signal text,special_consent_signal text,profile_signal text,review_state text)
LANGUAGE sql IMMUTABLE SET search_path TO ''
AS $fn$
 WITH evidence AS (SELECT coalesce(p_title,'') AS title,coalesce(p_description,'') AS description),
 signals AS (
 SELECT CASE WHEN description ~* '(us residents only|u[.]s[.] residents only|united states only|must (be|reside|live) (in|within) (the )?(united states|usa|uk|canada)|solo residentes en (estados unidos|canadá|reino unido))' THEN 'country_restriction_mentioned'
 WHEN p_location_scope IN ('global_remote','colombia','colombia_remote','latam_remote') THEN p_location_scope
 ELSE 'other_or_unspecified' END AS country,
 CASE WHEN description ~* '(fluent in english|english fluency|advanced english|native english|english proficiency.{0,25}(c1|c2)|inglés avanzado|inglés fluido|english (is )?required)' THEN 'english_requirement_mentioned'
 WHEN (title||' '||description) ~* '(spanish|español|castellano)' THEN 'spanish_role_mentioned_work_language_unconfirmed' ELSE 'work_language_unconfirmed' END AS lang,
 CASE WHEN description ~* '(application fee|registration fee|upfront fee|membership fee|processing fee|fee to apply|cuota de inscripción|pago inicial|tarifa de postulación|coste de inscripción)' THEN 'fee_mentioned_review_required' ELSE 'fee_not_established' END AS fee,
 CASE WHEN description ~* '(recordings of your voice|voice and likeness|participant and consent agreements|biometric data|data collection.{0,40}participation notice)' THEN 'special_consent_mentioned' ELSE 'consent_requirements_unconfirmed' END AS consent,
 CASE WHEN (title||' '||description) ~* '(years? of (professional |relevant )?experience|[0-9]+[+]? years?|bachelor|master.s degree|doctorate|phd|certification|licen[cs]e required|minimum qualifications|mandatory qualification|professional experience|work authorization|legal entity|registered company|experience required|años de experiencia|título profesional|título universitario|certificación|matrícula mercantil|persona jurídica|experiencia obligatoria)' THEN 'profile_requirement_mentioned' ELSE 'profile_unconfirmed' END AS profile
 FROM evidence)
 SELECT country,lang,fee,consent,profile,
 CASE WHEN country IN ('other_or_unspecified','country_restriction_mentioned') THEN 'location_review_required'
 WHEN consent='special_consent_mentioned' THEN 'special_consent_review_required'
 ELSE 'eligibility_review_required' END
 FROM signals
$fn$;

REVOKE EXECUTE ON FUNCTION sjm_ops.radar_mundial_filter_signals_v2(text,text,text) FROM PUBLIC;
