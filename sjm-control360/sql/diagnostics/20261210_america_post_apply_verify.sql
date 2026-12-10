-- READ-ONLY POST-APPLICATION VERIFICATION.
-- Run only after the candidate migration commits and before any assignment
-- event is inserted. This query does not read application case rows or secrets.

BEGIN TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '15s';

SELECT pg_catalog.jsonb_pretty(
    pg_catalog.jsonb_build_object(
        'captured_at', pg_catalog.clock_timestamp(),
        'server_version', current_setting('server_version'),
        'current_user', current_user,
        'session_user', session_user,
        'transaction_read_only', current_setting('transaction_read_only'),

        'selectors', (
            SELECT pg_catalog.jsonb_agg(
                pg_catalog.jsonb_build_object(
                    'signature', p.oid::pg_catalog.regprocedure::text,
                    'owner', p.proowner::pg_catalog.regrole::text,
                    'security_definer', p.prosecdef,
                    'search_path', p.proconfig,
                    'acl', p.proacl::text,
                    'calls_assignment_helper',
                        pg_catalog.strpos(
                            pg_catalog.pg_get_functiondef(p.oid),
                            'c360_america_relay_assignment_event_v1'
                        ) > 0,
                    'preserves_available_order_join',
                        CASE WHEN p.proname = 'radar_mundial_operational_batch_v2'
                             THEN pg_catalog.strpos(
                                 pg_catalog.lower(pg_catalog.pg_get_functiondef(p.oid)),
                                 'join sjm_ops.mando18_disponibles'
                             ) > 0
                             ELSE true
                        END
                )
                ORDER BY p.proname
            )
            FROM pg_catalog.pg_proc p
            JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'sjm_ops'
              AND p.oid IN (
                  'sjm_ops.radar_mundial_operational_batch_v2(text)'::pg_catalog.regprocedure,
                  'sjm_ops.radar_mundial_relevo_lote_v1(text)'::pg_catalog.regprocedure
              )
        ),

        'assignment_table', (
            SELECT pg_catalog.jsonb_build_object(
                'owner', c.relowner::pg_catalog.regrole::text,
                'rls_enabled', c.relrowsecurity,
                'rls_forced', c.relforcerowsecurity,
                'acl', c.relacl::text,
                'row_count', (SELECT count(*) FROM sjm_ops.c360_route_assignment_events_v1),
                'policy_count', (
                    SELECT count(*) FROM pg_catalog.pg_policy p
                    WHERE p.polrelid = c.oid
                ),
                'guard_triggers', (
                    SELECT pg_catalog.jsonb_agg(
                        pg_catalog.jsonb_build_object(
                            'name', t.tgname,
                            'enabled', t.tgenabled
                        )
                        ORDER BY t.tgname
                    )
                    FROM pg_catalog.pg_trigger t
                    WHERE t.tgrelid = c.oid
                      AND NOT t.tgisinternal
                ),
                'non_owner_grants', (
                    SELECT COALESCE(
                        pg_catalog.jsonb_agg(
                            pg_catalog.jsonb_build_object(
                                'grantee',
                                    CASE WHEN a.grantee = 0 THEN 'PUBLIC'
                                         ELSE r.rolname END,
                                'privilege', a.privilege_type
                            )
                        ),
                        '[]'::jsonb
                    )
                    FROM pg_catalog.aclexplode(
                        COALESCE(c.relacl, pg_catalog.acldefault('r', c.relowner))
                    ) a
                    LEFT JOIN pg_catalog.pg_roles r ON r.oid = a.grantee
                    WHERE a.grantee <> c.relowner
                )
            )
            FROM pg_catalog.pg_class c
            WHERE c.oid = 'sjm_ops.c360_route_assignment_events_v1'::pg_catalog.regclass
        ),

        'private_functions', (
            SELECT pg_catalog.jsonb_agg(
                pg_catalog.jsonb_build_object(
                    'signature', p.oid::pg_catalog.regprocedure::text,
                    'owner', p.proowner::pg_catalog.regrole::text,
                    'security_definer', p.prosecdef,
                    'search_path', p.proconfig,
                    'acl', p.proacl::text,
                    'public_execute', EXISTS (
                        SELECT 1
                        FROM pg_catalog.aclexplode(
                            COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
                        ) a
                        WHERE a.grantee = 0
                          AND a.privilege_type = 'EXECUTE'
                    )
                )
                ORDER BY p.proname
            )
            FROM pg_catalog.pg_proc p
            JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'sjm_ops'
              AND p.oid IN (
                  'sjm_ops.c360_america_relay_assignment_event_v1()'::pg_catalog.regprocedure,
                  'sjm_ops.c360_route_assignment_event_guard_v1()'::pg_catalog.regprocedure
              )
        ),

        'api_role_privileges', (
            SELECT COALESCE(
                pg_catalog.jsonb_agg(
                    pg_catalog.jsonb_build_object(
                        'role', r.rolname,
                        'schema_usage', pg_catalog.has_schema_privilege(r.rolname, 'sjm_ops', 'USAGE'),
                        'assignment_table_select',
                            pg_catalog.has_table_privilege(r.rolname, 'sjm_ops.c360_route_assignment_events_v1', 'SELECT'),
                        'assignment_table_insert',
                            pg_catalog.has_table_privilege(r.rolname, 'sjm_ops.c360_route_assignment_events_v1', 'INSERT'),
                        'helper_execute',
                            pg_catalog.has_function_privilege(r.rolname, 'sjm_ops.c360_america_relay_assignment_event_v1()', 'EXECUTE'),
                        'operational_selector_execute',
                            pg_catalog.has_function_privilege(r.rolname, 'sjm_ops.radar_mundial_operational_batch_v2(text)', 'EXECUTE'),
                        'relay_selector_execute',
                            pg_catalog.has_function_privilege(r.rolname, 'sjm_ops.radar_mundial_relevo_lote_v1(text)', 'EXECUTE')
                    )
                    ORDER BY r.rolname
                ),
                '[]'::jsonb
            )
            FROM pg_catalog.pg_roles r
            WHERE r.rolname IN ('anon', 'authenticated', 'service_role')
        ),

        'selector_row_counts', pg_catalog.jsonb_build_object(
            'operational_america',
                (SELECT count(*) FROM sjm_ops.radar_mundial_operational_batch_v2('america')),
            'relay_america',
                (SELECT count(*) FROM sjm_ops.radar_mundial_relevo_lote_v1('america')),
            'operational_cierre',
                (SELECT count(*) FROM sjm_ops.radar_mundial_operational_batch_v2('cierre')),
            'operational_europa_mena',
                (SELECT count(*) FROM sjm_ops.radar_mundial_operational_batch_v2('europa_mena')),
            'operational_asia_africa',
                (SELECT count(*) FROM sjm_ops.radar_mundial_operational_batch_v2('asia_africa')),
            'relay_cierre',
                (SELECT count(*) FROM sjm_ops.radar_mundial_relevo_lote_v1('cierre'))
        ),

        'cron_jobs', (
            SELECT COALESCE(
                pg_catalog.jsonb_agg(
                    pg_catalog.jsonb_build_object(
                        'jobid', j.jobid,
                        'schedule', j.schedule,
                        'username', j.username,
                        'active', j.active,
                        'command', j.command
                    )
                    ORDER BY j.jobid
                ),
                '[]'::jsonb
            )
            FROM cron.job j
            WHERE j.jobid IN (13, 27)
        )
    )
);
COMMIT;
