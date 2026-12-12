\set ON_ERROR_STOP on
-- Run only in an empty ephemeral PostgreSQL test database.
BEGIN;
CREATE SCHEMA sjm_ops;
\ir ../migrations/20261211070000_radar_rev240_chat2_github_regional_classifier.sql
DO $test$
DECLARE rec record; actual smallint;
BEGIN
  FOR rec IN SELECT * FROM (VALUES
    ('Official listing lists countries; Colombia is excluded', NULL::smallint),
    ('Official listing lists remote eligibility outside Colombia', NULL::smallint),
    ('Official posting lists all countries except Colombia', NULL::smallint),
    ('Official listing lists Colombia. Another clause excludes Colombia', NULL::smallint),
    ('Official posting lists Colombia, Mexico and Brazil', 1::smallint),
    ('Official listing lists Chile and Peru', 1::smallint),
    ('Official listing does not list Colombia', NULL::smallint)
  ) AS v(note, expected)
  LOOP
    actual := sjm_ops.c360_detect_radar_v1('radar_github_observations','synthetic',
      jsonb_build_object('eligibility_note',rec.note));
    IF actual IS DISTINCT FROM rec.expected THEN
      RAISE EXCEPTION 'Unexpected note-route %, expected % for %', actual,rec.expected,rec.note;
    END IF;
  END LOOP;
  actual := sjm_ops.c360_detect_radar_v1('radar_github_observations','synthetic',
    '{"country":"Canada","eligibility_note":"Official listing lists Colombia"}'::jsonb);
  IF actual IS DISTINCT FROM 2 THEN RAISE EXCEPTION 'Explicit region precedence lost'; END IF;
  RAISE NOTICE 'PASS 8 note-scope and explicit-region checks';
END
$test$;
ROLLBACK;
