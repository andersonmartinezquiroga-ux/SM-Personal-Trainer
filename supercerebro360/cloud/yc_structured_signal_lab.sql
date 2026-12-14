BEGIN;
CREATE TEMP TABLE yc_lab_marker(i int) ON COMMIT DROP;
CREATE FUNCTION pg_temp.yc_signal_v2(p_html text)
RETURNS text LANGUAGE plpgsql IMMUTABLE SET search_path TO '' AS $fn$
DECLARE raw text; d jsonb; props jsonb; batch text; deadline text; m text; season text; after_deadline boolean;
BEGIN
 IF p_html IS NULL OR pg_catalog.length(p_html)>2000000 THEN RETURN NULL; END IF;
 raw:=substring(p_html from 'data-page="([^"]+)"');
 IF raw IS NULL OR pg_catalog.length(raw)>500000 THEN RETURN NULL; END IF;
 BEGIN
 d:=replace(replace(replace(replace(replace(raw,'&quot;','"'),'&#39;',chr(39)),'&lt;','<'),'&gt;','>'),'&amp;','&')::jsonb;
 EXCEPTION WHEN invalid_text_representation THEN RETURN NULL; END;
 IF d->>'component' IS DISTINCT FROM 'ycdc_new/pages/ApplyToYCPage' THEN RETURN NULL; END IF;
 props:=d->'props';
 IF props->>'apply_url' IS DISTINCT FROM 'https://apply.ycombinator.com/home' OR jsonb_typeof(props->'is_after_deadline') IS DISTINCT FROM 'boolean' THEN RETURN NULL; END IF;
 batch:=props->>'batch_name_long'; deadline:=props->>'deadline'; season:=props->>'batch_season'; m:=props->>'batch_start_month';
 IF batch IS NULL OR batch !~ '^(Spring|Summer|Fall|Winter) 20[0-9]{2}$' OR season IS NULL OR split_part(batch,' ',1)<>season OR deadline IS NULL OR deadline !~ '^(January|February|March|April|May|June|July|August|September|October|November|December) ([1-9]|[12][0-9]|3[01])$' OR m IS NULL OR m !~ '^(January|February|March|April|May|June|July|August|September|October|November|December)$' THEN RETURN NULL; END IF;
 after_deadline:=(props->>'is_after_deadline')::boolean;
 -- Preserve the raw deadline as supplied: year/time zone not explicitly encoded in deadline field.
 RETURN 'yc;batch='||batch||';deadline_label='||deadline||';start_month='||m||';after_deadline='||after_deadline::text;
END $fn$;
WITH fixtures AS (
 SELECT '{"component":"ycdc_new/pages/ApplyToYCPage","props":{"apply_url":"https://apply.ycombinator.com/home","batch_name_long":"Spring 2027","batch_season":"Spring","batch_start_month":"March","deadline":"February 15","is_after_deadline":false}}'::jsonb d
), variants AS (
 SELECT 'valid' name,d,true expected FROM fixtures UNION ALL
 SELECT 'wrong_component',jsonb_set(d,'{component}','"wrong"'),false FROM fixtures UNION ALL
 SELECT 'wrong_url',jsonb_set(d,'{props,apply_url}','"https://example.invalid/"'),false FROM fixtures UNION ALL
 SELECT 'missing_deadline',d#-'{props,deadline}',false FROM fixtures UNION ALL
 SELECT 'bad_boolean',jsonb_set(d,'{props,is_after_deadline}','"false"'),false FROM fixtures UNION ALL
 SELECT 'closed_flag',jsonb_set(d,'{props,is_after_deadline}','true'),true FROM fixtures UNION ALL
 SELECT 'bad_batch',jsonb_set(d,'{props,batch_name_long}','"March"'),false FROM fixtures UNION ALL
 SELECT 'wrong_season',jsonb_set(d,'{props,batch_season}','"Winter"'),false FROM fixtures
), checks AS (
 SELECT name,expected,pg_temp.yc_signal_v2('<div data-page="'||replace(d::text,'"','&quot;')||'"></div>') IS NOT NULL AS actual FROM variants
 UNION ALL SELECT 'invalid_json',false,pg_temp.yc_signal_v2('<div data-page="invalid"></div>') IS NOT NULL
 UNION ALL SELECT 'no_data',false,pg_temp.yc_signal_v2('<title>Apply to YC</title>') IS NOT NULL
)
SELECT count(*) AS tests,count(*) FILTER(WHERE expected=actual) AS passed FROM checks;
SELECT pg_temp.yc_signal_v2(content) AS verified_live_signal FROM net._http_response WHERE id=200006;
ROLLBACK;