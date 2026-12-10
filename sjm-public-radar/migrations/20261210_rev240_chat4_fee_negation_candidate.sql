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
language_clauses AS (
    SELECT btrim(parts.clause_text) AS clause_text
    FROM evidence e
    CROSS JOIN LATERAL regexp_split_to_table(
        e.description,
        '[.!?;]+|[[:space:]]+(?:but|however|although|pero|sin embargo|aunque|excepto|salvo|and|or|nor|y|o|ni|while|whereas)[[:space:]]+',
        'i'
    ) AS parts(clause_text)
),
signals AS (
    SELECT
        CASE
            WHEN description ~* '(us residents only|u[.]s[.] residents only|united states only|must (be|reside|live) (in|within) (the )?(united states|usa|uk|canada)|solo residentes en (estados unidos|canadá|reino unido)|(?:applicants|candidates|employees|contractors|workers|participants)[^.!?;]{0,60}(?:must|need to|required to)[^.!?;]{0,40}(?:be based|be located|reside|live|be resident)[[:space:]]+in[[:space:]]+(?:the )?(?:united states|u[.]s[.]|usa|canada|united kingdom|uk|european union|eu|australia|new zealand|switzerland|germany|france|spain|netherlands|singapore|united arab emirates)|(?:right to work|work authorization|authorized to work)[^.!?;]{0,40}(?:in|within)[[:space:]]+(?:the )?(?:united states|u[.]s[.]|usa|canada|united kingdom|uk|european union|eu|australia|new zealand|switzerland|germany|france|spain|netherlands|singapore|united arab emirates)|only[[:space:]]+(?:applicants|candidates|residents|people|individuals)[^.!?;]{0,60}(?:from|based in|located in|residing in)[[:space:]]+(?:the )?(?:united states|u[.]s[.]|usa|canada|united kingdom|uk|european union|eu|australia|new zealand|switzerland|germany|france|spain|netherlands|singapore|united arab emirates)|(?:us|u[.]s[.]|canada|united kingdom|uk|european union|eu|australia|new zealand|switzerland|germany|france|spain|netherlands|singapore|united arab emirates)[[:space:]-]+based[[:space:]]+(?:applicants|candidates|residents|people|individuals)|must be (?:based|located|resident) in[[:space:]]+(?:the )?(?:united states|u[.]s[.]|usa|canada|united kingdom|uk|european union|eu|australia|new zealand|switzerland|germany|france|spain|netherlands|singapore|united arab emirates)|solo[[:space:]]+(?:personas|candidatos|postulantes|residentes)[^.!?;]{0,40}(?:residentes|ubicados|localizados|que residan)[[:space:]]+en[[:space:]]+(?:estados unidos|canadá|reino unido|españa|australia|nueva zelanda|suiza|alemania|francia|países bajos|singapur|emiratos árabes unidos))'
                THEN 'country_restriction_mentioned'
            WHEN lower(btrim(coalesce(p_location_scope,''))) IN ('colombia', 'colombia remote', 'remote colombia') THEN 'colombia'
            WHEN lower(btrim(coalesce(p_location_scope,''))) = 'colombia_explicit' THEN 'colombia_explicit'
            WHEN p_location_scope ~* '(^|[^[:alnum:]])(united states of america|united states|u[.]s[.]a[.]|usa|canada|united kingdom|uk|european union|eu|australia|new zealand|switzerland|germany|france|spain|netherlands|singapore|united arab emirates)([^[:alnum:]]|$)' THEN 'country_restriction_mentioned'
            WHEN p_location_scope ~* 'world[[:space:]-]*wide' AND (p_location_scope ~* 'remote' OR description ~* 'workplace type:[[:space:]]*remote') THEN 'global_remote'
            WHEN description ~* 'worldwide' AND description ~* '(workplace type:[[:space:]]*remote|remote)' THEN 'global_remote'
            WHEN p_location_scope IN ('global_remote', 'colombia', 'colombia_remote', 'latam_remote')
                THEN p_location_scope
            ELSE 'other_or_unspecified'
        END AS country,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM language_clauses l
                WHERE l.clause_text ~* '(fluent in english|english fluency|advanced english|native english|english proficiency.{0,25}(a1|a2|b1|b2|c1|c2)|(?:a1|a2|b1|b2|c1|c2)[[:space:]]+(?:level[[:space:]]+)?english|english.{0,25}(?:a1|a2|b1|b2|c1|c2)|professional (?:working )?proficiency in english|excellent (?:written and spoken|written|verbal) english|written english|spoken english|verbal english|strong (?:written and verbal )?english|written and spoken english|english language skills|english-speaking|bilingual.{0,20}english|proficient in english|proficiency in english|strong command of english|excellent command of english|upper-intermediate english|intermediate english|business fluent english|full professional proficiency in english|working language (?:is|will be) english|english is the working language|english communication skills|respond.{0,40}in english|communication.{0,40}in english|communicat(?:e|ion|ing).{0,50}in english|inglés avanzado|inglés fluido|inglés intermedio|english (is )?required)'
                  AND l.clause_text !~* '(optional|a plus|plus|preferred|not required|not mandatory|not essential|not necessary|nice to have|desirable|bonus|no english required|no english needed|english (is )?not required|english (is )?not mandatory|english not needed)'
            )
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
            WHEN description ~* '(recordings of your voice|voice and likeness|participant and consent agreements|biometric data|biometric information|data collection.{0,40}participation notice|consent to (?:voice|audio|video) recording|(?:voice|audio|video) recording consent|recording consent|consent to (?:collect|process|use) personal data|personal data (?:collection|processing) consent|image and likeness release|voice and image release|background check consent|participant release|consent form|waiver and release|release agreement)'
                THEN 'special_consent_mentioned'
            ELSE 'consent_requirements_unconfirmed'
        END AS consent,
        CASE
            WHEN (title || ' ' || description) ~* '(years? of (professional |relevant |coaching |training )?experience|[0-9]+[+]? years?|(?:one|two|three|four|five|six|seven|eight|nine|ten)[[:space:]]+years?([[:space:]]+of)?([[:space:]]+(professional|relevant|coaching|training))?[[:space:]]+experience|at least (?:one|two|three|four|five|six|seven|eight|nine|ten|[0-9]+) years?([[:space:]]+of)?([[:space:]]+(professional|relevant|coaching|training))?[[:space:]]+experience|minimum of (?:one|two|three|four|five|six|seven|eight|nine|ten|[0-9]+) years?([[:space:]]+of)?([[:space:]]+(professional|relevant|coaching|training))?[[:space:]]+experience|bachelor|master.s degree|university degree|college degree|degree in [[:alpha:] -]+|diploma (in|required)|academic qualification|professional qualification|personal trainer qualification|fitness instructor qualification|certified personal trainer|certified fitness instructor|two years[''’]? experience|exercise science degree|sports science degree|strength and conditioning certification|doctorate|phd|certification|licen[cs]e required|minimum qualifications|mandatory qualification|professional experience|work authorization|legal entity|registered company|experience required|credential required|años de experiencia|título profesional|título universitario|certificación|matrícula mercantil|persona jurídica|experiencia obligatoria)'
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
