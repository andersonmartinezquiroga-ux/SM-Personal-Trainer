-- READ-ONLY compatibility preflight for the proposed REV240 writer migration.
-- No row data, applicant PII, token values, DDL, DML, or permission changes.
-- Run only with an explicitly authorized read-only connection:
-- psql "$READ_ONLY_DSN" -X -v ON_ERROR_STOP=1 -f sjm-executor/sql/official_receipt_writer_compatibility_preflight.sql

BEGIN READ ONLY;

SELECT current_database() AS database_name,
       current_user AS inspected_as,
       current_setting('transaction_read_only') AS transaction_read_only;

-- Required relations and their ownership / RLS state.
WITH required(schema_name, relation_name) AS (
  VALUES
    ('sjm_ops', 'cases'),
    ('sjm_ops', 'application_submission_claims_v1'),
    ('sjm_ops', 'official_application_receipts_v1'),
    ('sjm_ops', 'official_application_receipt_evidence_v1'),
    ('vault', 'decrypted_secrets')
)
SELECT r.schema_name, r.relation_name,
       c.relkind,
       pg_catalog.pg_get_userbyid(c.relowner) AS owner,
       c.relrowsecurity AS rls_enabled,
       c.relforcerowsecurity AS rls_forced,
       (c.oid IS NOT NULL) AS exists
FROM required r
LEFT JOIN pg_catalog.pg_namespace n ON n.nspname = r.schema_name
LEFT JOIN pg_catalog.pg_class c
  ON c.relnamespace = n.oid AND c.relname = r.relation_name
ORDER BY r.schema_name, r.relation_name;

-- Column contract. Missing rows mean a required column is absent.
WITH expected(schema_name, relation_name, column_name, expected_type) AS (
  VALUES
    ('sjm_ops','cases','case_key','text'),
    ('sjm_ops','cases','source_url','text'),
    ('sjm_ops','cases','status','text'),
    ('sjm_ops','application_submission_claims_v1','claim_id','uuid'),
    ('sjm_ops','application_submission_claims_v1','case_key','text'),
    ('sjm_ops','application_submission_claims_v1','application_url','text'),
    ('sjm_ops','application_submission_claims_v1','claimed_at','timestamp with time zone'),
    ('sjm_ops','application_submission_claims_v1','state','text'),
    ('sjm_ops','official_application_receipts_v1','application_url','text'),
    ('sjm_ops','official_application_receipts_v1','case_key','text'),
    ('sjm_ops','official_application_receipts_v1','role_label','text'),
    ('sjm_ops','official_application_receipts_v1','receipt_origin','text'),
    ('sjm_ops','official_application_receipts_v1','gmail_message_id','text'),
    ('sjm_ops','official_application_receipts_v1','employer_reference','text'),
    ('sjm_ops','official_application_receipts_v1','received_at','timestamp with time zone'),
    ('sjm_ops','official_application_receipts_v1','recorded_at','timestamp with time zone'),
    ('sjm_ops','official_application_receipt_evidence_v1','claim_id','uuid'),
    ('sjm_ops','official_application_receipt_evidence_v1','case_key','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','application_url','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','role_label','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','receipt_origin','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','employer_reference','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','employer_reference_line','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','attempt_started_at','timestamp with time zone'),
    ('sjm_ops','official_application_receipt_evidence_v1','received_at','timestamp with time zone'),
    ('sjm_ops','official_application_receipt_evidence_v1','portal_response_url','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','portal_response_method','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','portal_page_url','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','portal_page_origin','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','portal_http_status','integer'),
    ('sjm_ops','official_application_receipt_evidence_v1','outgoing_post_count','integer'),
    ('sjm_ops','official_application_receipt_evidence_v1','receipt_marker','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','confirmation_text','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','receipt_evidence_sha256','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','payload_sha256','text'),
    ('sjm_ops','official_application_receipt_evidence_v1','recorded_at','timestamp with time zone'),
    ('vault','decrypted_secrets','name','text'),
    ('vault','decrypted_secrets','decrypted_secret','text')
)
SELECT e.schema_name, e.relation_name, e.column_name, e.expected_type,
       format_type(a.atttypid, a.atttypmod) AS actual_type,
       a.attnotnull AS not_null,
       (a.attnum IS NOT NULL) AS exists,
       CASE WHEN a.attnum IS NULL THEN 'MISSING'
            WHEN format_type(a.atttypid, a.atttypmod) = e.expected_type THEN 'TYPE_MATCH'
            ELSE 'TYPE_MISMATCH' END AS result
FROM expected e
LEFT JOIN pg_catalog.pg_namespace n ON n.nspname = e.schema_name
LEFT JOIN pg_catalog.pg_class c
  ON c.relnamespace = n.oid AND c.relname = e.relation_name
LEFT JOIN pg_catalog.pg_attribute a
  ON a.attrelid = c.oid AND a.attname = e.column_name
 AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY e.schema_name, e.relation_name, e.column_name;

-- Reservation timestamp must be NOT NULL for attempt-after-claim ordering.
-- Use to_regclass so a missing required table is reported, not fatal.
SELECT 'claimed_at' AS column_name,
       a.attnotnull AS not_null,
       CASE WHEN target.relation_oid IS NULL OR a.attnum IS NULL THEN 'MISSING'
            WHEN a.attnotnull IS TRUE THEN 'OK'
            ELSE 'INCOMPATIBLE_CLAIMED_AT_MUST_BE_NOT_NULL' END AS writer_compatibility
FROM (SELECT pg_catalog.to_regclass('sjm_ops.application_submission_claims_v1') AS relation_oid) target
LEFT JOIN pg_catalog.pg_attribute a
  ON a.attrelid = target.relation_oid
 AND a.attname = 'claimed_at'
 AND a.attnum > 0 AND NOT a.attisdropped;

-- Writer-critical summary/evidence nullability/default assumptions.
-- The site writer inserts gmail_message_id=NULL and omits both recorded_at columns.
SELECT tbl.relname AS table_name,
       a.attname AS column_name,
       a.attnotnull AS not_null,
       pg_catalog.pg_get_expr(d.adbin, d.adrelid) AS default_expression,
       CASE
         WHEN tbl.relname = 'official_application_receipts_v1'
              AND a.attname = 'gmail_message_id' AND a.attnotnull IS TRUE
           THEN 'INCOMPATIBLE_GMAIL_MESSAGE_ID_MUST_ALLOW_NULL'
         WHEN a.attname = 'recorded_at' AND d.oid IS NULL
           THEN 'INCOMPATIBLE_RECORDED_AT_DEFAULT_REQUIRED'
         ELSE 'OK'
       END AS writer_compatibility
FROM pg_catalog.pg_class tbl
JOIN pg_catalog.pg_namespace ns ON ns.oid = tbl.relnamespace
JOIN pg_catalog.pg_attribute a ON a.attrelid = tbl.oid
LEFT JOIN pg_catalog.pg_attrdef d
  ON d.adrelid = a.attrelid AND d.adnum = a.attnum
WHERE ns.nspname = 'sjm_ops'
  AND tbl.relname IN (
    'official_application_receipts_v1',
    'official_application_receipt_evidence_v1'
  )
  AND a.attnum > 0 AND NOT a.attisdropped
  AND (
    (tbl.relname = 'official_application_receipts_v1'
      AND a.attname IN ('gmail_message_id','recorded_at'))
    OR
    (tbl.relname = 'official_application_receipt_evidence_v1'
      AND a.attname = 'recorded_at')
  )
ORDER BY tbl.relname, a.attname;

-- Existing indexes, uniqueness and exact definitions on the three operational tables.
SELECT ns.nspname AS schema_name,
       tbl.relname AS table_name,
       idx.relname AS index_name,
       i.indisunique AS is_unique,
       i.indisprimary AS is_primary,
       i.indisvalid AS is_valid,
       pg_catalog.pg_get_indexdef(idx.oid) AS index_definition
FROM pg_catalog.pg_index i
JOIN pg_catalog.pg_class tbl ON tbl.oid = i.indrelid
JOIN pg_catalog.pg_namespace ns ON ns.oid = tbl.relnamespace
JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
WHERE ns.nspname = 'sjm_ops'
  AND tbl.relname IN (
    'cases', 'application_submission_claims_v1',
    'official_application_receipts_v1',
    'official_application_receipt_evidence_v1'
  )
ORDER BY tbl.relname, idx.relname;

-- Aggregate-only duplicate checks for the unique indexes this migration needs.
-- A role subject to RLS cannot reliably count every row. In that case report
-- UNKNOWN instead of a false zero. Only a superuser/BYPASSRLS role runs counts.
DO $duplicate_preflight$
DECLARE
  v_can_bypass_rls boolean;
  v_claim_duplicates bigint;
  v_receipt_identity_duplicates bigint;
  v_site_reference_duplicates bigint;
BEGIN
  SELECT (rolsuper OR rolbypassrls)
    INTO v_can_bypass_rls
  FROM pg_catalog.pg_roles
  WHERE rolname = current_user;

  IF COALESCE(v_can_bypass_rls, false) IS NOT TRUE THEN
    RAISE NOTICE 'duplicate_index_preconditions=UNKNOWN (current_role_does_not_bypass_rls)';
    RETURN;
  END IF;

  IF pg_catalog.to_regclass('sjm_ops.application_submission_claims_v1') IS NULL
     OR pg_catalog.to_regclass('sjm_ops.official_application_receipts_v1') IS NULL THEN
    RAISE NOTICE 'duplicate_index_preconditions=UNKNOWN (required_relation_missing)';
    RETURN;
  END IF;

  IF NOT pg_catalog.has_table_privilege(
       current_user, 'sjm_ops.application_submission_claims_v1', 'SELECT')
     OR NOT pg_catalog.has_table_privilege(
       current_user, 'sjm_ops.official_application_receipts_v1', 'SELECT') THEN
    RAISE NOTICE 'duplicate_index_preconditions=UNKNOWN (insufficient_table_privilege)';
    RETURN;
  END IF;

  SELECT count(*) INTO v_claim_duplicates
  FROM (
    SELECT claim_id, case_key, application_url
    FROM sjm_ops.application_submission_claims_v1
    GROUP BY claim_id, case_key, application_url
    HAVING count(*) > 1
  ) duplicates;

  SELECT count(*) INTO v_receipt_identity_duplicates
  FROM (
    SELECT case_key, application_url
    FROM sjm_ops.official_application_receipts_v1
    GROUP BY case_key, application_url
    HAVING count(*) > 1
  ) duplicates;

  SELECT count(*) INTO v_site_reference_duplicates
  FROM (
    SELECT employer_reference
    FROM sjm_ops.official_application_receipts_v1
    WHERE receipt_origin = 'site_confirmation'
      AND employer_reference IS NOT NULL
    GROUP BY employer_reference
    HAVING count(*) > 1
  ) duplicates;

  RAISE NOTICE 'duplicate_claim_identity_groups=%', v_claim_duplicates;
  RAISE NOTICE 'duplicate_receipt_case_url_groups=%', v_receipt_identity_duplicates;
  RAISE NOTICE 'duplicate_site_reference_groups=%', v_site_reference_duplicates;
END
$duplicate_preflight$;

-- Constraints and foreign-key targets.
SELECT ns.nspname AS schema_name,
       tbl.relname AS table_name,
       con.conname AS constraint_name,
       con.contype AS constraint_type,
       con.convalidated AS validated,
       pg_catalog.pg_get_constraintdef(con.oid, true) AS definition
FROM pg_catalog.pg_constraint con
JOIN pg_catalog.pg_class tbl ON tbl.oid = con.conrelid
JOIN pg_catalog.pg_namespace ns ON ns.oid = tbl.relnamespace
WHERE ns.nspname = 'sjm_ops'
  AND tbl.relname IN (
    'cases', 'application_submission_claims_v1',
    'official_application_receipts_v1',
    'official_application_receipt_evidence_v1'
  )
ORDER BY tbl.relname, con.conname;

-- Writer-critical CHECK constraints. Missing checks are acceptable; existing
-- checks must not exclude the new receipt state/origin values.
DO $writer_constraint_preflight$
DECLARE
  v_claims_oid oid;
  v_receipts_oid oid;
  v_claim_state_checks integer;
  v_claim_state_supported integer;
  v_receipt_origin_checks integer;
  v_receipt_origin_supported integer;
BEGIN
  v_claims_oid := pg_catalog.to_regclass('sjm_ops.application_submission_claims_v1');
  v_receipts_oid := pg_catalog.to_regclass('sjm_ops.official_application_receipts_v1');

  IF v_claims_oid IS NULL THEN
    RAISE NOTICE 'writer_claim_state_check=UNKNOWN (required_relation_missing)';
  ELSE
    SELECT count(*) INTO v_claim_state_checks
    FROM pg_catalog.pg_constraint c
    WHERE c.conrelid = v_claims_oid
      AND c.contype = 'c'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%state%';

    SELECT count(*) INTO v_claim_state_supported
    FROM pg_catalog.pg_constraint c
    WHERE c.conrelid = v_claims_oid
      AND c.contype = 'c'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%state%'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%reserved%'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%receipt_verified%';

    IF v_claim_state_checks > 0 AND v_claim_state_supported = 0 THEN
      RAISE EXCEPTION 'receipt_writer_claim_state_check_must_allow_receipt_verified';
    END IF;
    RAISE NOTICE 'writer_claim_state_check=compatible';
  END IF;

  IF v_receipts_oid IS NULL THEN
    RAISE NOTICE 'writer_receipt_origin_check=UNKNOWN (required_relation_missing)';
  ELSE
    SELECT count(*) INTO v_receipt_origin_checks
    FROM pg_catalog.pg_constraint c
    WHERE c.conrelid = v_receipts_oid
      AND c.contype = 'c'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%receipt_origin%';

    SELECT count(*) INTO v_receipt_origin_supported
    FROM pg_catalog.pg_constraint c
    WHERE c.conrelid = v_receipts_oid
      AND c.contype = 'c'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%receipt_origin%'
      AND pg_catalog.pg_get_constraintdef(c.oid) ILIKE '%site_confirmation%';

    IF v_receipt_origin_checks > 0 AND v_receipt_origin_supported = 0 THEN
      RAISE EXCEPTION 'receipt_writer_receipt_origin_check_must_allow_site_confirmation';
    END IF;
    RAISE NOTICE 'writer_receipt_origin_check=compatible';
  END IF;
END
$writer_constraint_preflight$;

-- RLS policies (definitions only; no table rows).
SELECT schemaname, tablename, policyname, permissive, roles,
       cmd, qual, with_check
FROM pg_catalog.pg_policies
WHERE schemaname = 'sjm_ops'
  AND tablename IN (
    'cases', 'application_submission_claims_v1',
    'official_application_receipts_v1',
    'official_application_receipt_evidence_v1'
  )
ORDER BY tablename, policyname;

-- Schema usage/create grants. The migration requires CREATE on sjm_ops for its owner.
SELECT n.nspname AS schema_name,
       pg_catalog.pg_get_userbyid(n.nspowner) AS owner,
       COALESCE(grantee.rolname, 'PUBLIC') AS grantee,
       acl.privilege_type, acl.is_grantable
FROM pg_catalog.pg_namespace n
CROSS JOIN LATERAL pg_catalog.aclexplode(
  COALESCE(n.nspacl, pg_catalog.acldefault('n', n.nspowner))
) AS acl
LEFT JOIN pg_catalog.pg_roles grantee ON grantee.oid = acl.grantee
WHERE n.nspname IN ('sjm_ops', 'vault')
ORDER BY n.nspname, grantee, acl.privilege_type;

-- Effective relation ACLs for the relevant tables, including inherited/default ACL entries.
SELECT ns.nspname AS schema_name, tbl.relname AS table_name,
       COALESCE(grantee.rolname, 'PUBLIC') AS grantee,
       acl.privilege_type, acl.is_grantable
FROM pg_catalog.pg_class tbl
JOIN pg_catalog.pg_namespace ns ON ns.oid = tbl.relnamespace
CROSS JOIN LATERAL pg_catalog.aclexplode(
  COALESCE(tbl.relacl, pg_catalog.acldefault('r', tbl.relowner))
) AS acl
LEFT JOIN pg_catalog.pg_roles grantee ON grantee.oid = acl.grantee
WHERE ns.nspname = 'sjm_ops'
  AND tbl.relname IN (
    'cases', 'application_submission_claims_v1',
    'official_application_receipts_v1',
    'official_application_receipt_evidence_v1'
  )
ORDER BY tbl.relname, grantee, acl.privilege_type;

-- Trigger definitions and enabled state for the append-only guards.
SELECT ns.nspname AS schema_name, tbl.relname AS table_name,
       trg.tgname AS trigger_name, trg.tgenabled AS enabled_state,
       pg_catalog.pg_get_triggerdef(trg.oid, true) AS definition
FROM pg_catalog.pg_trigger trg
JOIN pg_catalog.pg_class tbl ON tbl.oid = trg.tgrelid
JOIN pg_catalog.pg_namespace ns ON ns.oid = tbl.relnamespace
WHERE ns.nspname = 'sjm_ops'
  AND NOT trg.tgisinternal
  AND trg.tgname IN (
    'official_site_receipt_immutable_v1',
    'official_receipt_evidence_immutable_v1'
  )
ORDER BY tbl.relname, trg.tgname;

-- Required role identities and RLS bypass attributes (metadata only).
SELECT rolname, rolsuper, rolbypassrls, rolcanlogin
FROM pg_catalog.pg_roles
WHERE rolname IN ('anon', 'authenticated', 'service_role')
ORDER BY rolname;

-- Function identity and execute grants, if the RPC already exists.
SELECT p.oid::regprocedure AS function_identity,
       pg_catalog.pg_get_userbyid(p.proowner) AS owner,
       p.prosecdef AS security_definer,
       p.proconfig AS function_settings,
       COALESCE(grantee.rolname, 'PUBLIC') AS grantee,
       acl.privilege_type, acl.is_grantable
FROM pg_catalog.pg_proc p
JOIN pg_catalog.pg_namespace ns ON ns.oid = p.pronamespace
LEFT JOIN LATERAL pg_catalog.aclexplode(
  COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
) AS acl ON true
LEFT JOIN pg_catalog.pg_roles grantee ON grantee.oid = acl.grantee
WHERE ns.nspname = 'public'
  AND p.proname = 'sjm_c360_official_receipt_writer_v1'
ORDER BY function_identity, grantee;

-- SECURITY DEFINER owner capability check. Every value is a boolean.
SELECT p.oid::regprocedure AS function_identity,
       pg_catalog.pg_get_userbyid(p.proowner) AS function_owner,
       r.rolsuper AS owner_is_superuser,
       r.rolbypassrls AS owner_bypasses_rls,
       pg_catalog.has_schema_privilege(p.proowner, 'sjm_ops', 'USAGE') AS owner_sjm_ops_usage,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.cases') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.cases', 'SELECT') END AS owner_cases_select,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.application_submission_claims_v1') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.application_submission_claims_v1', 'SELECT') END AS owner_claims_select,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.application_submission_claims_v1') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.application_submission_claims_v1', 'UPDATE') END AS owner_claims_update,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.official_application_receipts_v1') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipts_v1', 'SELECT') END AS owner_receipts_select,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.official_application_receipts_v1') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipts_v1', 'INSERT') END AS owner_receipts_insert,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.official_application_receipt_evidence_v1') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipt_evidence_v1', 'SELECT') END AS owner_evidence_select,
       CASE WHEN pg_catalog.to_regclass('sjm_ops.official_application_receipt_evidence_v1') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'sjm_ops.official_application_receipt_evidence_v1', 'INSERT') END AS owner_evidence_insert,
       CASE WHEN pg_catalog.to_regclass('vault.decrypted_secrets') IS NULL THEN false
            ELSE pg_catalog.has_table_privilege(p.proowner, 'vault.decrypted_secrets', 'SELECT') END AS owner_vault_select
FROM pg_catalog.pg_proc p
JOIN pg_catalog.pg_namespace ns ON ns.oid = p.pronamespace
JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
WHERE ns.nspname = 'public'
  AND p.proname = 'sjm_c360_official_receipt_writer_v1';

-- Presence-only Vault check. The secret value is never selected or printed.
DO $preflight$
DECLARE
  v_present boolean;
BEGIN
  IF pg_catalog.to_regclass('vault.decrypted_secrets') IS NULL THEN
    RAISE NOTICE 'expected_writer_secret_present=UNKNOWN (vault view missing)';
    RETURN;
  END IF;
  BEGIN
    EXECUTE
      'SELECT EXISTS (
         SELECT 1 FROM vault.decrypted_secrets
         WHERE name = $1 AND decrypted_secret IS NOT NULL
           AND length(decrypted_secret) >= 25
       )'
      INTO v_present
      USING 'sjm_ypai_submit_token_20261017';
    RAISE NOTICE 'expected_writer_secret_present=%', v_present;
  EXCEPTION
    WHEN insufficient_privilege THEN
      RAISE NOTICE 'expected_writer_secret_present=UNKNOWN (insufficient privilege)';
    WHEN undefined_column THEN
      RAISE NOTICE 'expected_writer_secret_present=UNKNOWN (vault view contract mismatch)';
  END;
END
$preflight$;

COMMIT;
