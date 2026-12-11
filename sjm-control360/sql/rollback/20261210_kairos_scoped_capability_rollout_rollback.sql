-- KAIRÓS / CONTROL 360 — SAFE ROLLBACK OF ADDITIVE SCOPED RPCS
-- Keeps private capability, audit and queue-request tables as inert records.
-- Revokes every non-owner capability before removing the new RPC surface.
-- Legacy owner RPCs and the legacy allowlist are not changed.

BEGIN;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='30s';

DO $preflight$
DECLARE
  v_allowlist integer;
  v_devices integer;
  v_owner uuid;
BEGIN
  IF current_user<>'postgres' OR session_user<>'postgres' THEN
    RAISE EXCEPTION 'Stopped: rollback requires postgres session_user';
  END IF;
  IF pg_catalog.to_regclass('sjm_ops.kairos_principal_capabilities_v1') IS NULL
     OR pg_catalog.to_regclass('sjm_ops.kairos_access_audit_v1') IS NULL
     OR pg_catalog.to_regclass('sjm_ops.kairos_queue_requests_v1') IS NULL
     OR pg_catalog.to_regprocedure('sjm_ops.kairos_authorize_v1(text,smallint)') IS NULL THEN
    RAISE EXCEPTION 'Stopped: capability rollout is not fully installed';
  END IF;

  SELECT count(*) INTO v_allowlist FROM sjm_ops.kairos_mentor_allowed_v1;
  SELECT count(DISTINCT owner_id) INTO v_devices
  FROM public.sjm_kairos_phone_devices_v1 WHERE enabled=true;
  SELECT u.id INTO v_owner
  FROM auth.users u
  JOIN sjm_ops.kairos_mentor_allowed_v1 a
    ON a.email_sha256=pg_catalog.encode(
      extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
    )
  JOIN public.sjm_kairos_phone_devices_v1 d ON d.owner_id=u.id AND d.enabled=true
  WHERE u.email_confirmed_at IS NOT NULL AND u.is_anonymous=false
    AND u.deleted_at IS NULL
    AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp());

  IF v_allowlist<>1 OR v_devices<>1 OR v_owner IS NULL THEN
    RAISE EXCEPTION 'Stopped: rollback requires the original single allowlisted owner and single enabled device owner';
  END IF;
END;
$preflight$;

WITH owner_user AS (
  SELECT DISTINCT u.id
  FROM auth.users u
  JOIN sjm_ops.kairos_mentor_allowed_v1 a
    ON a.email_sha256=pg_catalog.encode(
      extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
    )
  JOIN public.sjm_kairos_phone_devices_v1 d ON d.owner_id=u.id AND d.enabled=true
  WHERE u.email_confirmed_at IS NOT NULL AND u.is_anonymous=false
    AND u.deleted_at IS NULL
    AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
),
revoked AS (
  UPDATE sjm_ops.kairos_principal_capabilities_v1 c
  SET revoked_at=COALESCE(c.revoked_at,pg_catalog.now())
  WHERE c.user_id<>(SELECT id FROM owner_user)
    AND c.revoked_at IS NULL
  RETURNING c.user_id
),
counts AS (
  SELECT user_id,count(*)::integer AS changed
  FROM revoked GROUP BY user_id
)
INSERT INTO sjm_ops.kairos_access_audit_v1(
  actor_id,target_user_id,profile,action,radar_scope,changed_count,expires_at
)
SELECT (SELECT id FROM owner_user),counts.user_id,'rollback_non_owner','rollback',0,counts.changed,NULL
FROM counts;

DROP FUNCTION IF EXISTS public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz);
DROP FUNCTION IF EXISTS public.sjm_kairos_queue_requests_read_v1(text);
DROP FUNCTION IF EXISTS public.sjm_kairos_my_access_v1();
DROP FUNCTION IF EXISTS public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz);
DROP FUNCTION IF EXISTS public.sjm_kairos_queue_review_v1(uuid,text);
DROP FUNCTION IF EXISTS public.sjm_kairos_queue_request_v1(smallint,text);
DROP FUNCTION IF EXISTS public.sjm_kairos_queue_read_v1(smallint);
DROP FUNCTION IF EXISTS public.sjm_kairos_radar_read_v1(smallint);
DROP FUNCTION IF EXISTS public.sjm_kairos_ui_alert_v2(text);
DROP FUNCTION IF EXISTS sjm_ops.kairos_authorize_v1(text,smallint);

DO $postflight$
BEGIN
  IF pg_catalog.to_regprocedure('public.sjm_kairos_access_admin_v1(uuid,text,smallint,text,timestamptz)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_review_v1(uuid,text)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_request_v1(smallint,text)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_read_v1(smallint)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_radar_read_v1(smallint)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_ui_alert_v2(text)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_my_access_v1()') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_queue_requests_read_v1(text)') IS NOT NULL
     OR pg_catalog.to_regprocedure('public.sjm_kairos_access_admin_email_v1(text,text,smallint,text,timestamptz)') IS NOT NULL
     OR pg_catalog.to_regprocedure('sjm_ops.kairos_authorize_v1(text,smallint)') IS NOT NULL THEN
    RAISE EXCEPTION 'Postflight failed: new scoped RPC surface remains after rollback';
  END IF;

  IF EXISTS(
    SELECT 1 FROM sjm_ops.kairos_principal_capabilities_v1
    WHERE user_id NOT IN (
      SELECT u.id
      FROM auth.users u
      JOIN sjm_ops.kairos_mentor_allowed_v1 a
        ON a.email_sha256=pg_catalog.encode(
          extensions.digest(pg_catalog.lower(pg_catalog.btrim(u.email)),'sha256'),'hex'
        )
      JOIN public.sjm_kairos_phone_devices_v1 d ON d.owner_id=u.id AND d.enabled=true
      WHERE u.email_confirmed_at IS NOT NULL AND u.is_anonymous=false
        AND u.deleted_at IS NULL
        AND (u.banned_until IS NULL OR u.banned_until<=pg_catalog.statement_timestamp())
    )
      AND revoked_at IS NULL
  ) THEN
    RAISE EXCEPTION 'Postflight failed: non-owner active capability remains';
  END IF;

  IF pg_catalog.to_regclass('sjm_ops.kairos_access_audit_v1') IS NULL
     OR pg_catalog.to_regclass('sjm_ops.kairos_queue_requests_v1') IS NULL THEN
    RAISE EXCEPTION 'Postflight failed: audit or request history was not preserved';
  END IF;
END;
$postflight$;

COMMIT;
