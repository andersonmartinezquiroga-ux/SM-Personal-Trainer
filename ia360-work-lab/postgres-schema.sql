-- LAB ONLY: execute only in an authorized isolated Postgres schema.
-- Do not apply to production or the restricted Radar reader.
CREATE TABLE IF NOT EXISTS ia360_superbrain_tasks_lab (
 id uuid PRIMARY KEY,
 owner_id text NOT NULL,
 idempotency_hash char(64) NOT NULL,
 intent text NOT NULL,
 specialist text NOT NULL,
 approval_required boolean NOT NULL DEFAULT false,
 status text NOT NULL CHECK(status IN ('queued','running','succeeded','failed','needs_approval')),
 attempt_count integer NOT NULL DEFAULT 0,
 max_attempts integer NOT NULL DEFAULT 3,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 lease_owner text,
 lease_until timestamptz,
 result_ref text,
 error_code text,
 UNIQUE(owner_id,idempotency_hash)
);
CREATE INDEX IF NOT EXISTS ia360_superbrain_tasks_lab_claim_idx
 ON ia360_superbrain_tasks_lab(status,created_at) WHERE status='queued';
