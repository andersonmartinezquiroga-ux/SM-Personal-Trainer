CREATE OR REPLACE VIEW sjm_ops.radar_history_identity_v1 WITH (security_invoker=true) AS
 WITH base AS (
         SELECT r.source_system,
            r.source_id,
            r.resolved_radar,
            r.organization,
            r.opportunity,
            r.raw_status,
            r.review_stage,
            r.verification_level,
            r.last_changed_at,
            r.official_url,
            COALESCE(NULLIF(r.payload ->> 'case_key'::text, ''::text), NULLIF(r.payload ->> 'original_key'::text, ''::text),
                CASE
                    WHEN r.source_system = 'cases'::text THEN r.source_id
                    ELSE NULL::text
                END) AS original_key,
            COALESCE(c.case_key, cc.case_key, ac.case_key) AS linked_case,
                CASE
                    WHEN NULLIF(TRIM(BOTH FROM r.organization), ''::text) IS NOT NULL AND NULLIF(TRIM(BOTH FROM r.opportunity), ''::text) IS NOT NULL AND NULLIF(TRIM(BOTH FROM r.official_url), ''::text) IS NOT NULL THEN md5(concat_ws(chr(31), regexp_replace(lower(TRIM(BOTH FROM r.organization)), '[[:space:]]+'::text, ' '::text, 'g'::text), regexp_replace(lower(TRIM(BOTH FROM r.opportunity)), '[[:space:]]+'::text, ' '::text, 'g'::text), regexp_replace(TRIM(BOTH FROM r.official_url), '/+$'::text, ''::text), COALESCE(r.payload ->> 'cycle'::text, ''::text)))
                    ELSE NULL::text
                END AS signature
           FROM sjm_ops.control360_radar_resolved_v3 r
             LEFT JOIN sjm_ops.cases c ON c.case_key = COALESCE(NULLIF(r.payload ->> 'case_key'::text, ''::text), NULLIF(r.payload ->> 'original_key'::text, ''::text), r.source_id)
             LEFT JOIN sjm_ops.control360_radar_queue_reconciled_v4 v ON v.source_system = r.source_system AND v.source_id = r.source_id
             LEFT JOIN sjm_ops.cases cc ON cc.case_key = v.case_key_conciliado
 LEFT JOIN sjm_ops.c360_radar_case_aliases_v1 a ON a.source_system=r.source_system AND a.source_id=r.source_id
 LEFT JOIN sjm_ops.cases ac ON ac.case_key=a.case_key
        ), keys AS (
         SELECT base.original_key,
            min(base.linked_case) AS linked_case
           FROM base
          WHERE base.original_key IS NOT NULL
          GROUP BY base.original_key
         HAVING count(DISTINCT base.linked_case) = 1
        ), keyed AS (
         SELECT b_1.source_system,
            b_1.source_id,
            b_1.resolved_radar,
            b_1.organization,
            b_1.opportunity,
            b_1.raw_status,
            b_1.review_stage,
            b_1.verification_level,
            b_1.last_changed_at,
            b_1.official_url,
            b_1.original_key,
            b_1.linked_case,
            b_1.signature,
            COALESCE(b_1.linked_case, k.linked_case) AS canonical_case
           FROM base b_1
             LEFT JOIN keys k USING (original_key)
        ), signatures AS (
         SELECT keyed.signature,
            min(keyed.canonical_case) AS canonical_case,
            count(DISTINCT keyed.canonical_case) AS n,
            count(DISTINCT keyed.original_key) AS key_count
           FROM keyed
          WHERE keyed.signature IS NOT NULL
          GROUP BY keyed.signature
        )
 SELECT b.source_system,
    b.source_id,
    b.resolved_radar,
    b.organization,
    b.opportunity,
    b.raw_status,
    b.review_stage,
    b.verification_level,
    b.last_changed_at,
    b.official_url,
    COALESCE(b.canonical_case,
        CASE
            WHEN s.n = 1 AND s.key_count <= 1 THEN s.canonical_case
            ELSE NULL::text
        END) AS canonical_case,
        CASE
            WHEN b.canonical_case IS NOT NULL THEN 'case:'::text || b.canonical_case
            WHEN s.n = 1 AND s.key_count <= 1 THEN 'case:'::text || s.canonical_case
            WHEN b.original_key IS NOT NULL THEN 'original:'::text || b.original_key
            WHEN b.signature IS NOT NULL AND s.n = 0 AND s.key_count = 0 THEN 'exact:'::text || b.signature
            ELSE (('source:'::text || b.source_system) || ':'::text) || b.source_id
        END AS history_key
   FROM keyed b
     LEFT JOIN signatures s USING (signature);
REVOKE ALL ON sjm_ops.radar_history_identity_v1 FROM PUBLIC,anon,authenticated;