-- Laboratory candidate wrapped in a rollback; do not paste as a production migration.
-- Changes only YC visible deadline extraction; keeps separate source contracts.
BEGIN;
CREATE OR REPLACE FUNCTION pg_temp.sjm_extract_public_signal_lab(p_source text, p_html text)
 RETURNS text
 LANGUAGE sql
 IMMUTABLE
 SET search_path TO ''
AS $function$
SELECT CASE
  WHEN p_source='yc-official' THEN
    (SELECT CASE WHEN count(DISTINCT lower(m[1]))=1 THEN min(m[1]) END FROM regexp_matches(CASE WHEN octet_length(p_html)<=1048576 THEN regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(p_html,'<script(?:[[:space:]][^>]*)?>(?:(?!</script[[:space:]]*>).)*</script[[:space:]]*>',' ','gis'),'<style(?:[[:space:]][^>]*)?>(?:(?!</style[[:space:]]*>).)*</style[[:space:]]*>',' ','gis'),'<!--.*?-->','','gs'),'<[^>]*>',' ','g'),'[[:space:]]+',' ','g') ELSE NULL END, '(?i)\ydeadline to apply on[- ]time (?:is|was) [A-Za-z]+ [0-9]{1,2}(?:, 20[0-9]{2})? at [0-9]{1,2}(?::[0-9]{2})?[ ]?(?:am|pm) (?:PT|PST|PDT)\y', 'g') AS hits(m))
  WHEN p_source='techstars-official' THEN
    'techstars-anywhere:'||(position('Techstars Anywhere Accelerator' IN coalesce(p_html,''))>0)::text ||
    ';northwestern-medicine:'||(position('Northwestern Medicine' IN coalesce(p_html,''))>0)::text ||
    ';official-accelerators:'||(position('Techstars Accelerators' IN coalesce(p_html,''))>0)::text
  WHEN p_source LIKE 'mit-solve-%' THEN
    'mit-challenge-2027:'||p_source||
    ';application-deadline:'||coalesce(substring(
      regexp_replace(regexp_replace(coalesce(p_html,''),'<[^>]*>',' ','g'),'[[:space:]]+',' ','g')
      FROM '(?i)Deadline to Submit ([A-Za-z]+ [0-9]{1,2}, 20[0-9]{2} [0-9]{1,2}:[0-9]{2}(am|pm) [A-Z]+)'), 'not-found')||
    ';accepting:'||(strpos(lower(coalesce(p_html,'')),'accepting solutions')>0)::text
  WHEN p_source='tools-competition-2027' THEN
    'tools-competition-2027;'||
    'deadline-oct13:'||(strpos(lower(coalesce(p_html,'')),'october 13, 2026')>0)::text||
    ';time-1159:'||(strpos(lower(coalesce(p_html,'')),'11:59:59')>0)::text||
    ';rules-available:'||(strpos(lower(coalesce(p_html,'')),'official rules')>0)::text
  WHEN p_source='startup-chile-build' THEN
    'startup-chile-build:'||(strpos(lower(coalesce(p_html,'')),'build')>0)::text||
    ';next-call:'||(strpos(lower(coalesce(p_html,'')),'next application')>0)::text||
    ';stay-tuned:'||(strpos(lower(coalesce(p_html,'')),'stay tuned')>0)::text
  ELSE NULL END;
$function$;
WITH inputs(name,p_html,expected) AS (VALUES
('split','<p>The deadline to apply on time is <!-- -->February <b>15</b><!-- --> at 8pm PT.</p>','deadline to apply on time is February 15 at 8pm PT'),
('hyphen','<p>The deadline to apply on-time was December 1 at 5:30 pm PST.</p>','deadline to apply on-time was December 1 at 5:30 pm PST'),
('no timestamp','<p>Applications are open!</p>',NULL),
('ignored scripts','<script>deadline to apply on time is January 1 at 8pm PT</script><p>No deadline here.</p><script>none</script>',NULL),
('multiple scripts','<script>none</script><p>deadline to apply on time is May 1 at 8pm PT</p><script>none</script>','deadline to apply on time is May 1 at 8pm PT'),
('two dates', '<p>deadline to apply on time is May 1 at 8pm PT</p><p>deadline to apply on time is June 1 at 8pm PT</p>',NULL),
('duplicate same date','<p>deadline to apply on time is May 1 at 8pm PT</p><p>deadline to apply on time is May 1 at 8pm PT</p>','deadline to apply on time is May 1 at 8pm PT'),
('oversize','deadline to apply on time is May 1 at 8pm PT'||repeat('x',1048576),NULL),
('no timezone','<p>deadline to apply on time is February 15 at 8pm</p>',NULL)
) SELECT name, (pg_temp.sjm_extract_public_signal_lab('yc-official',p_html)) IS NOT DISTINCT FROM expected AS passed FROM inputs;
SELECT length(pg_temp.sjm_extract_public_signal_lab('techstars-official','Techstars Anywhere Accelerator Northwestern Medicine Techstars Accelerators')) > 0 AS other_source_kept,
 pg_temp.sjm_extract_public_signal_lab('unknown','deadline to apply on time is May 1 at 8pm PT') IS NULL AS unknown_source_rejected;
ROLLBACK;
