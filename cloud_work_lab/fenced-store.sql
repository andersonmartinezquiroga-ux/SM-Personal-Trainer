-- LAB ONLY. Execute only in authorized isolated PostgreSQL, not Radar.
ALTER TABLE ia360_superbrain_tasks_lab
 ADD COLUMN IF NOT EXISTS fencing_token bigint NOT NULL DEFAULT 0;
-- Existing statuses queued/running/needs_approval remain unchanged.
