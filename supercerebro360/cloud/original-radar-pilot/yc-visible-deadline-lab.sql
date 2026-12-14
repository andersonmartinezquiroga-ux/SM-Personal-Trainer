-- SELECT-only regression for the YC deadline extractor. No network calls or migrations.
-- Real response independently evaluated in read-only mode, exact HTML not included.
WITH inputs(name,p_html,expected) AS (VALUES
('split','<p>The deadline to apply on time is <!-- -->February <b>15</b><!-- --> at 8pm PT.</p>','deadline to apply on time is February 15 at 8pm PT'),
('hyphen','<p>The deadline to apply on-time was December 1 at 5:30 pm PST.</p>','deadline to apply on-time was December 1 at 5:30 pm PST'),
('no timestamp','<p>Applications are open!</p>',NULL),
('ignored scripts','<script>deadline to apply on time is January 1 at 8pm PT</script><p>No deadline here.</p><script>none</script>',NULL),
('multiple scripts','<script>none</script><p>deadline to apply on time is May 1 at 8pm PT</p><script>none</script>','deadline to apply on time is May 1 at 8pm PT'),
('no timezone','<p>deadline to apply on time is February 15 at 8pm</p>',NULL)
) SELECT name, (substring(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(p_html,'<script(?:[[:space:]][^>]*)?>(?:(?!</script[[:space:]]*>).)*</script[[:space:]]*>',' ','gis'),'<style(?:[[:space:]][^>]*)?>(?:(?!</style[[:space:]]*>).)*</style[[:space:]]*>',' ','gis'),'<!--.*?-->','','gs'),'<[^>]*>',' ','g'),'[[:space:]]+',' ','g') FROM '(?i)\ydeadline to apply on[- ]time (?:is|was) [A-Za-z]+ [0-9]{1,2}(?:, 20[0-9]{2})? at [0-9]{1,2}(?::[0-9]{2})?[ ]?(?:am|pm) (?:PT|PST|PDT)\y')) IS NOT DISTINCT FROM expected AS passed FROM inputs;
