-- Radar Mundial Rev240 / Chat 2
-- Extend the existing regional classifier to consume the actual fields emitted
-- by the scheduled GitHub observation connector. No new table, worker, cron job,
-- submission path, permission, or deployment is introduced by this migration.
--
-- The source view exposes opportunity_name as payload.program and the positive
-- location evidence in payload.eligibility_note. The previous classifier only
-- inspected payload.country/region plus a narrow label list, leaving Colombia /
-- LATAM feed observations unassigned.

CREATE OR REPLACE FUNCTION sjm_ops.c360_detect_radar_v1(
  p_source text,
  p_id text,
  p_data jsonb
)
RETURNS smallint
LANGUAGE plpgsql
IMMUTABLE
SET search_path TO ''
AS $function$
DECLARE
  country text := lower(coalesce(p_data->>'country', p_data->>'region', ''));
  label text := lower(concat_ws(' ',
    p_id,
    p_data->>'original_key',
    p_data->>'source_key',
    p_data->>'case_key',
    p_data->>'entity',
    p_data->>'organization',
    p_data->>'program',
    p_data->>'program_label',
    p_data->>'title',
    p_data->>'role_label',
    p_data->>'employer_label'
  ));
  geo_label text := lower(concat_ws(' ',
    p_data->>'program',
    p_data->>'title',
    p_data->>'opportunity_name',
    p_data->>'role_label',
    p_data->>'employer_label'
  ));
  geo_note text := lower(coalesce(p_data->>'eligibility_note', ''));
BEGIN
  IF p_source='radar3_candidates' OR p_source='radar3_alerts' THEN
    RETURN 3;
  END IF;

  IF p_source ~ '^radar_chat_[1-6]$' THEN
    RETURN substring(p_source from '([1-6])$')::smallint;
  END IF;

  -- These legacy prefixes identify radar ownership, NOT a verified submission.
  -- Do not infer ownership from an applicant's residence or interface language.
  IF p_source='airtable_opportunities'
     AND p_data->>'original_key' LIKE 'radar6x7-%' THEN
    RETURN 6;
  END IF;
  IF p_source='airtable_opportunities'
     AND p_data->>'original_key' LIKE 'radar-latam-%' THEN
    RETURN 1;
  END IF;

  IF label ~ '(^|[^a-z])radar1[:_-]' THEN RETURN 1; END IF;
  IF label ~ '(^|[^a-z])radar2[:_-]' THEN RETURN 2; END IF;
  IF label ~ '(^|[^a-z])radar3[:_-]' THEN RETURN 3; END IF;
  IF label ~ '(^|[^a-z])radar4[:_-]' THEN RETURN 4; END IF;
  IF label ~ '(^|[^a-z])radar5[:_-]' THEN RETURN 5; END IF;
  IF label ~ '(^|[^a-z])radar6[:_-]' THEN RETURN 6; END IF;

  -- Explicit country / region fields retain precedence over title-derived hints.
  -- Radar 1 covers Latin America and the Caribbean, not only the former short list.
  IF country ~ '(colombia|chile|méxico|mexico|perú|peru|brasil|brazil|argentina|costa rica|panamá|panama|ecuador|bolivia|paraguay|uruguay|venezuela|guatemala|honduras|el salvador|nicaragua|belice|belize|cuba|república dominicana|republica dominicana|haití|haiti|jamaica|trinidad|barbados|bahamas|guyana|surinam|suriname|puerto rico|latino|latam|latin america|south america|caribbean|caribe|centroamérica|centroamerica)' THEN
    RETURN 1;
  END IF;
  IF country ~ '(estados unidos|united states|^usa$|canadá|canada)' THEN RETURN 2; END IF;
  IF country ~ '(europa|italia|noruega|reino unido|francia|alemania|españa)' THEN RETURN 3; END IF;
  IF country ~ '(oriente medio|arabia saudita|emiratos|catar|omán|oman|egypt|egipto|morocco|marruecos)' THEN RETURN 4; END IF;
  IF country ~ '(asia|oceanía|china|japón|japan|australia|nueva zelanda|korea|corea|india)' THEN RETURN 5; END IF;
  IF country ~ '(sudáfrica|sudafrica|south africa|kenia|kenya|nigeria|ghana|uganda|ruanda|rwanda)' THEN RETURN 6; END IF;

  -- The GitHub observation view stores its public listing name in payload.program.
  -- Use only explicit geographic terms in that name; generic Spanish-language
  -- or worldwide opportunities remain unassigned.
  IF geo_label ~ '(colombia|colombian|chile|méxico|mexico|perú|peru|brasil|brazil|argentina|costa rica|panamá|panama|ecuador|bolivia|paraguay|uruguay|venezuela|guatemala|honduras|el salvador|nicaragua|belice|belize|cuba|dominican republic|república dominicana|republica dominicana|haití|haiti|jamaica|trinidad|barbados|bahamas|guyana|surinam|suriname|puerto rico|latam|latin america|latinoamérica|latinoamerica|hispanoamérica|hispanoamerica|south america|caribbean|caribe|centroamérica|centroamerica)' THEN
    RETURN 1;
  END IF;

  -- Some feed titles omit the country while the official eligibility note states
  -- it explicitly. Accept only positive "official posting/listing lists ..." text;
  -- a negative note such as "does not list Colombia" must not assign Radar 1.
  IF geo_note !~* '(^|[^a-z])(exclud(e|es|ed|ing)|outside|except|not|ineligible|unavailable|excepto|exclu(y|i)[a-záéíóú]*)([^a-z]|$)'
     AND geo_note ~* 'official[[:space:]]+(posting|listing)[[:space:]]+lists?[^.]{0,80}(colombia|chile|méxico|mexico|perú|peru|brasil|brazil|argentina|costa rica|panamá|panama|ecuador|bolivia|paraguay|uruguay|venezuela|guatemala|honduras|el salvador|nicaragua|belize|belice|cuba|república dominicana|republica dominicana|dominican republic|haiti|haití|jamaica|trinidad|barbados|bahamas|guyana|surinam|suriname|puerto rico|latam|latin america|latinoamérica|latinoamerica|hispanoamérica|hispanoamerica|south america|caribbean|caribe|centroamérica|centroamerica)' THEN
    RETURN 1;
  END IF;

  IF label ~ '(^|[^a-z])ypai([^a-z]|$)' THEN
    IF label ~ 'ypai[^[:space:]]*-co-[0-9]+' THEN RETURN 1; END IF;
    RETURN NULL;
  END IF;

  IF label ~ 'wmf|we make future|ai for future|aifestival' THEN RETURN 3; END IF;
  IF label ~ 'nba launchpad|techstars|amd developer|nvidia inception|mit solve' THEN RETURN 2; END IF;
  IF label ~ 'beeah|future pioneers award|future health.*abu dhabi|itlaq|mostaql|ureed|one million startups' THEN RETURN 4; END IF;
  IF label ~ 'pcbway|jlcpcb|elecrow|apnic|isif asia' THEN RETURN 5; END IF;
  IF label ~ 'zindi|terawork|selar' THEN RETURN 6; END IF;
  IF label ~ 'incae|invertec|tauret|gaming tools|compumax|fundación click|fundacion click|colnodo|mintic|innpulsa|cámara de comercio de bogotá' THEN RETURN 1; END IF;

  RETURN NULL;
END
$function$;
