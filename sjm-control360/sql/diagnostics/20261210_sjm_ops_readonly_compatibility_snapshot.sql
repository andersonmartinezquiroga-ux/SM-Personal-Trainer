-- READ-ONLY COMPATIBILITY SNAPSHOT for the America relay candidate.
-- Run with an approved read-only connection using the SAME effective role as
-- the service runtime, or capture that role separately. A SQL-editor session
-- running as an administrator is not a substitute for the runtime role.
-- Only the two selectors and c360_radar_claim_gate_v1 definition are included;
-- inspect these limited definitions locally and redact literal secrets before sharing.
--
-- Safe invocation:
--   psql -X -v ON_ERROR_STOP=1 -f this_file.sql > sjm_ops_readonly_snapshot.json
-- The transaction is explicitly READ ONLY and is committed at the end.
BEGIN TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '15s';

-- SNAPSHOT_QUERY_BEGIN
SELECT pg_catalog.jsonb_pretty(
  pg_catalog.jsonb_build_object(
    'capture', pg_catalog.jsonb_build_object(
      'captured_at_utc', pg_catalog.clock_timestamp(),
      'server_version', pg_catalog.current_setting('server_version'),
      'database', pg_catalog.current_database(),
      'session_user', session_user,
      'current_user', current_user,
      'active_role_setting', pg_catalog.current_setting('role', true),
      'transaction_read_only', pg_catalog.current_setting('transaction_read_only')
    ),
    'schema', (
      SELECT pg_catalog.jsonb_build_object(
        'oid', n.oid,
        'name', n.nspname,
        'owner', owner_role.rolname,
        'acl_raw', n.nspacl::text,
        'acl_expanded', COALESCE((
          SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
            'grantee', CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE grantee_role.rolname END,
            'grantee_oid', a.grantee,
            'grantor_oid', a.grantor,
            'privilege', a.privilege_type,
            'grantable', a.is_grantable
          ) ORDER BY a.grantee, a.privilege_type)
          FROM pg_catalog.aclexplode(
            COALESCE(n.nspacl, pg_catalog.acldefault('n', n.nspowner))
          ) a
          LEFT JOIN pg_catalog.pg_roles grantee_role ON grantee_role.oid = a.grantee
        ), '[]'::jsonb),
        'current_user_has_usage', pg_catalog.has_schema_privilege(current_user, n.oid, 'USAGE'),
        'current_user_has_create', pg_catalog.has_schema_privilege(current_user, n.oid, 'CREATE')
      )
      FROM pg_catalog.pg_namespace n
      JOIN pg_catalog.pg_roles owner_role ON owner_role.oid = n.nspowner
      WHERE n.nspname = 'sjm_ops'
    ),
    'relations', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'name', c.relname,
        'kind', c.relkind,
        'owner', owner_role.rolname,
        'persistence', c.relpersistence,
        'row_security_enabled', c.relrowsecurity,
        'row_security_forced', c.relforcerowsecurity,
        'replica_identity', c.relreplident,
        'options', c.reloptions,
        'acl_raw', c.relacl::text,
        'acl_expanded', COALESCE((
          SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
            'grantee', CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE grantee_role.rolname END,
            'grantee_oid', a.grantee,
            'grantor_oid', a.grantor,
            'privilege', a.privilege_type,
            'grantable', a.is_grantable
          ) ORDER BY a.grantee, a.privilege_type)
          FROM pg_catalog.aclexplode(COALESCE(
            c.relacl,
            pg_catalog.acldefault(CASE WHEN c.relkind = 'S' THEN 'S'::"char" ELSE 'r'::"char" END, c.relowner)
          )) a
          LEFT JOIN pg_catalog.pg_roles grantee_role ON grantee_role.oid = a.grantee
        ), '[]'::jsonb)
      ) ORDER BY c.relname)
      FROM pg_catalog.pg_class c
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
      JOIN pg_catalog.pg_roles owner_role ON owner_role.oid = c.relowner
      WHERE n.nspname = 'sjm_ops'
        AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
    ), '[]'::jsonb),
    'columns', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'relation', c.relname,
        'ordinal', a.attnum,
        'name', a.attname,
        'type', pg_catalog.format_type(a.atttypid, a.atttypmod),
        'not_null', a.attnotnull,
        'identity', a.attidentity,
        'generated', a.attgenerated,
        'collation', CASE WHEN a.attcollation = 0 THEN NULL ELSE a.attcollation::pg_catalog.regcollation::text END,
        'default_expression', pg_catalog.pg_get_expr(ad.adbin, ad.adrelid)
      ) ORDER BY c.relname, a.attnum)
      FROM pg_catalog.pg_attribute a
      JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
      LEFT JOIN pg_catalog.pg_attrdef ad ON ad.adrelid = c.oid AND ad.adnum = a.attnum
      WHERE n.nspname = 'sjm_ops'
        AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
        AND a.attnum > 0
        AND NOT a.attisdropped
    ), '[]'::jsonb),
    'constraints', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'relation', c.relname,
        'name', con.conname,
        'type', con.contype,
        'definition', pg_catalog.pg_get_constraintdef(con.oid, true),
        'validated', con.convalidated,
        'deferrable', con.condeferrable,
        'initially_deferred', con.condeferred
      ) ORDER BY c.relname, con.conname)
      FROM pg_catalog.pg_constraint con
      JOIN pg_catalog.pg_class c ON c.oid = con.conrelid
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'sjm_ops'
    ), '[]'::jsonb),
    'indexes', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'relation', c.relname,
        'name', idx.relname,
        'definition', pg_catalog.pg_get_indexdef(i.indexrelid),
        'unique', i.indisunique,
        'primary', i.indisprimary,
        'valid', i.indisvalid,
        'ready', i.indisready,
        'replica_identity', i.indisreplident
      ) ORDER BY c.relname, idx.relname)
      FROM pg_catalog.pg_index i
      JOIN pg_catalog.pg_class c ON c.oid = i.indrelid
      JOIN pg_catalog.pg_class idx ON idx.oid = i.indexrelid
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'sjm_ops'
    ), '[]'::jsonb),
    'triggers', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'relation', c.relname,
        'name', t.tgname,
        'enabled', t.tgenabled,
        'definition', pg_catalog.pg_get_triggerdef(t.oid, true)
      ) ORDER BY c.relname, t.tgname)
      FROM pg_catalog.pg_trigger t
      JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'sjm_ops'
        AND NOT t.tgisinternal
    ), '[]'::jsonb),
    'policies', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'table', pol.tablename,
        'name', pol.policyname,
        'permissive', pol.permissive,
        'roles', pol.roles,
        'command', pol.cmd,
        'using', pol.qual,
        'with_check', pol.with_check
      ) ORDER BY pol.tablename, pol.policyname)
      FROM pg_catalog.pg_policies pol
      WHERE pol.schemaname = 'sjm_ops'
    ), '[]'::jsonb),
    'functions', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'signature', p.oid::pg_catalog.regprocedure::text,
        'name', p.proname,
        'kind', p.prokind,
        'identity_arguments', pg_catalog.pg_get_function_identity_arguments(p.oid),
        'result', pg_catalog.pg_get_function_result(p.oid),
        'language', lang.lanname,
        'owner', owner_role.rolname,
        'security_definer', p.prosecdef,
        'volatility', p.provolatile,
        'parallel', p.proparallel,
        'configuration', p.proconfig,
        'acl_raw', p.proacl::text,
        'acl_expanded', COALESCE((
          SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
            'grantee', CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE grantee_role.rolname END,
            'grantee_oid', a.grantee,
            'grantor_oid', a.grantor,
            'privilege', a.privilege_type,
            'grantable', a.is_grantable
          ) ORDER BY a.grantee, a.privilege_type)
          FROM pg_catalog.aclexplode(COALESCE(
            p.proacl, pg_catalog.acldefault('f', p.proowner)
          )) a
          LEFT JOIN pg_catalog.pg_roles grantee_role ON grantee_role.oid = a.grantee
        ), '[]'::jsonb),
        'current_user_can_execute', pg_catalog.has_function_privilege(current_user, p.oid, 'EXECUTE'),
        'definition', pg_catalog.pg_get_functiondef(p.oid)
      ) ORDER BY p.proname, pg_catalog.pg_get_function_identity_arguments(p.oid))
      FROM pg_catalog.pg_proc p
      JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
      JOIN pg_catalog.pg_language lang ON lang.oid = p.prolang
      JOIN pg_catalog.pg_roles owner_role ON owner_role.oid = p.proowner
      WHERE n.nspname = 'sjm_ops'
        AND p.prokind IN ('f', 'p')
        AND p.proname IN (
          'radar_mundial_operational_batch_v2',
          'radar_mundial_relevo_lote_v1',
          'c360_radar_claim_gate_v1'
        )
    ), '[]'::jsonb),
    'default_privileges', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'owner', owner_role.rolname,
        'schema', CASE WHEN d.defaclnamespace = 0 THEN NULL ELSE ns.nspname END,
        'object_type', d.defaclobjtype,
        'acl_raw', d.defaclacl::text,
        'acl_expanded', COALESCE((
          SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
            'grantee', CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE grantee_role.rolname END,
            'grantee_oid', a.grantee,
            'grantor_oid', a.grantor,
            'privilege', a.privilege_type,
            'grantable', a.is_grantable
          ) ORDER BY a.grantee, a.privilege_type)
          FROM pg_catalog.aclexplode(d.defaclacl) a
          LEFT JOIN pg_catalog.pg_roles grantee_role ON grantee_role.oid = a.grantee
        ), '[]'::jsonb)
      ) ORDER BY owner_role.rolname, d.defaclobjtype, d.defaclnamespace)
      FROM pg_catalog.pg_default_acl d
      JOIN pg_catalog.pg_roles owner_role ON owner_role.oid = d.defaclrole
      LEFT JOIN pg_catalog.pg_namespace ns ON ns.oid = d.defaclnamespace
      WHERE (d.defaclnamespace = 0 OR d.defaclnamespace = (
        SELECT n.oid FROM pg_catalog.pg_namespace n WHERE n.nspname = 'sjm_ops'
      ))
      AND d.defaclrole IN (
        SELECT n.nspowner FROM pg_catalog.pg_namespace n WHERE n.nspname = 'sjm_ops'
        UNION
        SELECT r.oid FROM pg_catalog.pg_roles r WHERE r.rolname IN (current_user, session_user)
        UNION
        SELECT p.proowner
        FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'sjm_ops'
          AND p.proname IN (
            'radar_mundial_operational_batch_v2',
            'radar_mundial_relevo_lote_v1',
            'c360_radar_claim_gate_v1'
          )
      )
    ), '[]'::jsonb),
    'role_context', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'role', r.rolname,
        'is_current_user', r.rolname = current_user,
        'is_session_user', r.rolname = session_user,
        'can_login', r.rolcanlogin,
        'is_superuser', r.rolsuper,
        'can_create_roles', r.rolcreaterole,
        'can_create_databases', r.rolcreatedb,
        'inherits_privileges', r.rolinherit,
        'bypasses_rls', r.rolbypassrls,
        'is_replication_role', r.rolreplication
      ) ORDER BY r.rolname)
        'is_replication_role', r.rolreplication,
        'memberships', COALESCE((
          SELECT pg_catalog.jsonb_agg(m.rolname ORDER BY m.rolname)
          FROM pg_catalog.pg_roles m
          WHERE m.oid <> r.oid
            AND pg_catalog.pg_has_role(r.rolname, m.rolname, 'MEMBER')
        ), '[]'::jsonb)
      ) ORDER BY r.rolname)
      FROM pg_catalog.pg_roles r
      WHERE r.oid IN (
        SELECT n.nspowner
        FROM pg_catalog.pg_namespace n
        WHERE n.nspname = 'sjm_ops'
        UNION
        SELECT p.proowner
        FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'sjm_ops'
          AND p.proname IN (
            'radar_mundial_operational_batch_v2',
            'radar_mundial_relevo_lote_v1',
            'c360_radar_claim_gate_v1'
          )
        UNION
        SELECT r2.oid
        FROM pg_catalog.pg_roles r2
        WHERE r2.rolname IN (current_user, session_user)
      )
    ), '[]'::jsonb),
    'current_user_memberships', COALESCE((
      SELECT pg_catalog.jsonb_agg(m.rolname ORDER BY m.rolname)
      FROM pg_catalog.pg_roles m
      WHERE m.rolname <> current_user
        AND pg_catalog.pg_has_role(current_user, m.rolname, 'MEMBER')
    ), '[]'::jsonb),
    'effective_relation_privileges', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'relation', c.relname,
        'select', pg_catalog.has_table_privilege(current_user, c.oid, 'SELECT'),
        'insert', pg_catalog.has_table_privilege(current_user, c.oid, 'INSERT'),
        'update', pg_catalog.has_table_privilege(current_user, c.oid, 'UPDATE'),
        'delete', pg_catalog.has_table_privilege(current_user, c.oid, 'DELETE'),
        'truncate', pg_catalog.has_table_privilege(current_user, c.oid, 'TRUNCATE'),
        'references', pg_catalog.has_table_privilege(current_user, c.oid, 'REFERENCES'),
        'trigger', pg_catalog.has_table_privilege(current_user, c.oid, 'TRIGGER')
      ) ORDER BY c.relname)
      FROM pg_catalog.pg_class c
      JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'sjm_ops'
        AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
    ), '[]'::jsonb),
    'selector_dependencies', COALESCE((
      SELECT pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
        'function', p.oid::pg_catalog.regprocedure::text,
        'dependency_type', d.deptype,
        'referenced_object', pg_catalog.pg_describe_object(d.refclassid, d.refobjid, d.refobjsubid)
      ) ORDER BY p.proname, pg_catalog.pg_describe_object(d.refclassid, d.refobjid, d.refobjsubid))
      FROM pg_catalog.pg_proc p
      JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
      JOIN pg_catalog.pg_depend d
        ON d.classid = 'pg_catalog.pg_proc'::pg_catalog.regclass
       AND d.objid = p.oid
      WHERE n.nspname = 'sjm_ops'
        AND p.proname IN ('radar_mundial_operational_batch_v2', 'radar_mundial_relevo_lote_v1')
    ), '[]'::jsonb)
  )
) AS snapshot;
-- SNAPSHOT_QUERY_END

COMMIT;
