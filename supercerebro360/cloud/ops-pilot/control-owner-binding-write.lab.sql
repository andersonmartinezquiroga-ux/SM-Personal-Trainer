-- Laboratory-only. One transactional insert for the retained order and its
-- narrow approval. A failed binding rolls back the order automatically.
WITH stamp AS MATERIALIZED (SELECT clock_timestamp() as clicked_at),
ord AS (
 INSERT INTO sjm_ops.command_jobs(request_key,instruction,intent,tool_code,action_code,target_scope,
    authorization_level,status,requested_at,result,evidence)
 SELECT $1,'Operaciones: solicitud piloto retenida','ops40_panel_pilot_v1','control','ops40_native_pilot_hold',
    'internal_owner_pilot','supervised','needs_authorization',clicked_at,'{}'::jsonb,'{}'::jsonb
 FROM stamp WHERE $7::timestamptz>clicked_at
 ON CONFLICT (request_key) DO NOTHING
 RETURNING id,request_key,requested_at
)
INSERT INTO sjm_ops.ops40_owner_binding_lab(command_id,request_key,owner_digest,session_digest,
 panel,audience,target_slot,clicked_at,expires_at)
SELECT id,request_key,$2,$3,$4,$5,$6,requested_at,least($7::timestamptz,requested_at+interval '5 minutes')
FROM ord
RETURNING command_id;
