-- Disposable laboratory database only; not a production migration.
-- Never bridged to anon/authenticated clients. A trusted panel writer will
-- have to persist this binding in the same transaction as the retained row.
CREATE TABLE sjm_ops.ops40_owner_binding_lab (
  command_id bigint NOT NULL REFERENCES sjm_ops.command_jobs(id),
  request_key text PRIMARY KEY REFERENCES sjm_ops.command_jobs(request_key),
  owner_digest text NOT NULL CHECK (owner_digest ~ '^[a-f0-9]{64}$'),
  session_digest text NOT NULL CHECK (session_digest ~ '^[a-f0-9]{64}$'),
  panel text NOT NULL,
  audience text NOT NULL,
  target_slot smallint NOT NULL CHECK (target_slot BETWEEN 1 AND 40),
  clicked_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL CHECK (expires_at > clicked_at AND expires_at <= clicked_at + interval '5 minutes'),
  revoked_at timestamptz,
  single_pilot boolean NOT NULL DEFAULT true UNIQUE CHECK (single_pilot),
  UNIQUE (command_id)
);
REVOKE ALL ON sjm_ops.ops40_owner_binding_lab FROM PUBLIC;
