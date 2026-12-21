-- STAGED / DO NOT RUN without explicit owner authorization.
-- Existing Neon laboratory only. No changes to Radar, the planner, public grants,
-- existing rows, table schema, schedules, passwords, or production.
-- This creates a NOLOGIN role. Activation and secret handling are separate
-- authorization steps in an existing approved host, never source code or chat.
-- Scope: SELECT only eleven execution-related columns (all rows of the lab queue),
-- seven execution-only UPDATE columns; synthetic task/owner scope enforced by
-- the existing worker host, queue SQL and lease fencing. This is NOT row-level RLS.
BEGIN;
DO $gate$
BEGIN
 IF current_database() IS DISTINCT FROM 'neondb'
    OR current_setting('neon.branch_id', true) IS DISTINCT FROM 'br-long-poetry-aw1aojd0' THEN
   RAISE EXCEPTION 'REFUSING_NON_LAB_BRANCH';
 END IF;
 IF to_regclass('public.ia360_superbrain_tasks_lab') IS NULL THEN
   RAISE EXCEPTION 'LAB_QUEUE_MISSING';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='ia360_superbrain_worker_lab_2112') THEN
   RAISE EXCEPTION 'CANDIDATE_ROLE_ALREADY_EXISTS_REVIEW_REQUIRED';
 END IF;
END;
$gate$;
CREATE ROLE ia360_superbrain_worker_lab_2112 NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
GRANT USAGE ON SCHEMA public TO ia360_superbrain_worker_lab_2112;
GRANT SELECT (id,owner_id,intent,specialist,status,approval_required,attempt_count,max_attempts,created_at,lease_owner,lease_until)
 ON TABLE public.ia360_superbrain_tasks_lab TO ia360_superbrain_worker_lab_2112;
GRANT UPDATE (status,lease_owner,lease_until,attempt_count,updated_at,result_ref,error_code)
 ON TABLE public.ia360_superbrain_tasks_lab TO ia360_superbrain_worker_lab_2112;
COMMIT;
