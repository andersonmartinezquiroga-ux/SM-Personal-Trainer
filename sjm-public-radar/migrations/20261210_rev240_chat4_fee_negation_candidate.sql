-- Radar Mundial / Revision 240 / Chat 4
-- CANDIDATE PATCH ONLY — NOT DEPLOYED.
-- Authoritative source migration recovered from
-- supabase_migrations.schema_migrations:
-- version 20261210024325 / radar_mundial_revision240_filter_profile_v2
-- source SQL MD5: 5cae46afbdef3abd2aec62db63dea1d0
-- The source migration also guards two functions, adds profile_signal,
-- and replaces triage_tick + sync_preparation_action. This candidate does
-- NOT replay those changes; it is a narrow delta to the filter function only.
-- The live ACL was read back as {postgres=X/postgres}; anon, authenticated,
-- and service_role cannot execute. CREATE OR REPLACE preserves existing ACLs;
-- an explicit REVOKE below also keeps PUBLIC denied in a fresh test database.
-- No triage rows, dispatch rows, schedules, stages, or submissions are changed.
--
-- Fee mentions are evaluated clause-by-clause. Explicit negation suppresses
-- a false positive only in its own clause; a later positive clause remains
-- visible for manual review. This is a screening signal, not legal advice or
-- eligibility approval.

CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_filter_signals_v2(
    p_location_scope text,
    p_title text,
    p_description text
)
RETURNS TABLE(
    location_signal text,
    work_language_signal text,
    fee_signal text,
    special_consent_signal text,
    profile_signal text,
    review_state text
)
LANGUAGE sql
IMMUTABLE
SET search_path TO ''
AS $function$
WITH evidence AS (
    SELECT
        coalesce(p_title, '') AS title,
        coalesce(p_description, '') AS description
),
fee_clauses AS (
    SELECT btrim(parts.clause_text) AS clause_text
    FROM evidence e
    CROSS JOIN LATERAL regexp_split_to_table(
        regexp_replace(
            regexp_replace(
                e.description,
                ',[[:space:]]*(or|nor|ni|o)[[:space:]]*',
                ' \1 ',
                'gi'
            ),
            '((?:application|registration|upfront|membership|processing)[[:space:]]+fees?)[[:space:]]*,',
            '\1;',
            'gi'
        ),
        '[.!?;]+|[[:space:]]+(?:but|however|except|although|pero|sin embargo|aunque|excepto|salvo|sino|and|y|while|whereas)[[:space:]]+',
        'i'
    ) AS parts(clause_text)
),
signals AS (
    SELECT
        CASE
            WHEN description ~* '(us residents only|u[.]s[.] residents only|united states only|must (be|reside|live) (in|within) (the )?(united states|usa|uk|canada)|solo residentes en (estados unidos|canadá|reino unido))'
                THEN 'country_restriction_mentioned'
            WHEN p_location_scope IN ('global_remote', 'colombia', 'colombia_remote', 'latam_remote')
                THEN p_location_scope
            ELSE 'other_or_unspecified'
        END AS country,
        CASE
            WHEN description ~* '(fluent in english|english fluency|advanced english|native english|english proficiency.{0,25}(c1|c2)|inglés avanzado|inglés fluido|english (is )?required)'
                THEN 'english_requirement_mentioned'
            WHEN (title || ' ' || description) ~* '(spanish|español|castellano)'
                THEN 'spanish_role_mentioned_work_language_unconfirmed'
            ELSE 'work_language_unconfirmed'
        END AS lang,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM fee_clauses f
                WHERE f.clause_text ~* '(application fees?|registration fees?|upfront fees?|membership fees?|processing fees?|fee to apply|cuota de inscripción|pago inicial|tarifa de postulación|coste de inscripción)'
                  AND f.clause_text !~* '(^|[^[:alnum:]_])(?:no(?:[[:space:]]+(?:hay|se[[:space:]]+cobra|se[[:space:]]+requiere))?|without|sin)[[:space:]]+(?:(?:(?:an?[[:space:]]+|the[[:space:]]+)?(?:application|registration|upfront|membership|processing)(?:[[:space:]]+fees?)?)(?:[[:space:]]*(?:,[[:space:]]*|or[[:space:]]+|nor[[:space:]]+|and[[:space:]]+|ni[[:space:]]+|o[[:space:]]+)(?:(?:an?[[:space:]]+|the[[:space:]]+)?(?:application|registration|upfront|membership|processing)(?:[[:space:]]+fees?)?))*|fees?|charge|cost|coste|costo|cuota|tarifa|pago)'
                  AND f.clause_text !~* '(application fees?|registration fees?|upfront fees?|membership fees?|processing fees?|fee to apply|cuota de inscripción|pago inicial|tarifa de postulación|coste de inscripción)[^.!?;]{0,60}(?:(?:is|are)[[:space:]]+)?(?:not required|not necessary|not needed|not applicable|not charged|waived|free of charge|no charge|no se cobra|no es obligatorio|no es obligatoria|no se requiere|no es necesario|no es necesaria|no aplica|no requerido|no requerida)'
                  AND f.clause_text !~* '(^|[^[:alnum:]_])not[[:space:]]+(?:required|necessary|needed)[[:space:]]+to[[:space:]]+pay[[:space:]]+(?:an?[[:space:]]+|the[[:space:]]+)?(?:application|registration|upfront|membership|processing)?[[:space:]]*(?:fees?|charge|cost|coste|costo|cuota|tarifa|pago)'
            )
                THEN 'fee_mentioned_review_required'
            ELSE 'fee_not_established'
        END AS fee,
        CASE
            WHEN description ~* '(recordings of your voice|voice and likeness|participant and consent agreements|biometric data|data collection.{0,40}participation notice)'
                THEN 'special_consent_mentioned'
            ELSE 'consent_requirements_unconfirmed'
        END AS consent,
        CASE
            WHEN (title || ' ' || description) ~* '(years? of (professional |relevant )?experience|[0-9]+[+]? years?|bachelor|master.s degree|doctorate|phd|certification|licen[cs]e required|minimum qualifications|mandatory qualification|professional experience|work authorization|legal entity|registered company|experience required|años de experiencia|título profesional|título universitario|certificación|matrícula mercantil|persona jurídica|experiencia obligatoria)'
                THEN 'profile_requirement_mentioned'
            ELSE 'profile_unconfirmed'
        END AS profile
    FROM evidence
)
SELECT
    country,
    lang,
    fee,
    consent,
    profile,
    CASE
        WHEN country IN ('other_or_unspecified', 'country_restriction_mentioned')
            THEN 'location_review_required'
        WHEN consent = 'special_consent_mentioned'
            THEN 'special_consent_review_required'
        ELSE 'eligibility_review_required'
    END
FROM signals;
$function$;

REVOKE EXECUTE ON FUNCTION sjm_ops.radar_mundial_filter_signals_v2(text,text,text) FROM PUBLIC;
