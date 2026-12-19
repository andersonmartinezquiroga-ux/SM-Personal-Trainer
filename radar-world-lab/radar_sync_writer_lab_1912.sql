-- Isolated branch work-ia360-receipt-1612, database ia360_render_pilot ONLY.
-- First create a vacant namespace for the managed least-privilege role bootstrap.
-- Do not store any data in this namespace; the API creates the identity in read_only
-- mode limited to this namespace, never public or neon_superuser.
CREATE SCHEMA ia360_radar_sync_access_lab AUTHORIZATION neondb_owner;
-- Neon managed role ia360_radar_sync_writer_lab_1912 provisioned separately.
-- After creation, grant only the required columns of the existing aggregate table.
-- No permission to DELETE, TRUNCATE, replace digest/payload, or access other tables.
GRANT USAGE ON SCHEMA public TO ia360_radar_sync_writer_lab_1912;
GRANT SELECT (snapshot_sha256,captured_at,payload), INSERT (snapshot_sha256,captured_at,payload), UPDATE (captured_at)
ON public.radar_aggregate_snapshot_lab TO ia360_radar_sync_writer_lab_1912;
