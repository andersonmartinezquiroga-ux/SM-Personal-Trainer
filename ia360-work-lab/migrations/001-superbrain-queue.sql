CREATE TABLE public.ia360_superbrain_tasks_lab (
 id uuid PRIMARY KEY, owner_id text NOT NULL, idempotency_hash text NOT NULL,
 intent text NOT NULL, specialist text NOT NULL, approval_required boolean NOT NULL,
 status text NOT NULL CHECK (status IN ('queued','needs_approval','running','succeeded','failed')),
 attempt_count integer NOT NULL CHECK (attempt_count >= 0),
 max_attempts integer NOT NULL CHECK (max_attempts > 0 AND attempt_count <= max_attempts),
 created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
 lease_owner text, lease_until timestamptz, result_ref text, error_code text,
 UNIQUE(owner_id,idempotency_hash),
 CHECK ((status='running' AND lease_owner IS NOT NULL AND lease_until IS NOT NULL) OR (status<>'running' AND lease_owner IS NULL AND lease_until IS NULL))
);
