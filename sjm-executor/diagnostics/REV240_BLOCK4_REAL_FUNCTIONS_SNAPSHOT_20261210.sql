-- READ-ONLY SOURCE SNAPSHOT — NOT A MIGRATION; DO NOT EXECUTE AGAINST PRODUCTION.
-- Captured from sjm_ops on 2026-12-10 for isolated REV240 Chat 8 follow-up review.
-- These are exact existing function definitions, not modified copies.

-- Function: c360_official_receipt_queue_proof_v1(p_case_key text, p_dedupe_key text)
CREATE OR REPLACE FUNCTION sjm_ops.c360_official_receipt_queue_proof_v1(p_case_key text, p_dedupe_key text)
 RETURNS boolean
 LANGUAGE sql
 STABLE
 SET search_path TO ''
AS $function$
 SELECT EXISTS (
   SELECT 1 FROM sjm_ops.official_application_receipts_v1 r
   JOIN sjm_ops.cases c
     ON c.case_key=r.case_key AND c.source_url=r.application_url
   -- Outbox.source_key is FK to monitored public_sources, NOT to applications.
   -- For official receipt alerts the case is derived from the exact hashed
   -- case+URL receipt key. An explicit case_key, when present, must still match.
   WHERE (p_case_key IS NULL OR r.case_key=p_case_key)
     AND c.status IN ('application_sent','response')
     AND p_dedupe_key='official-receipt:'||
          pg_catalog.md5(r.case_key||':'||r.application_url)
     AND (
       r.receipt_origin='site_confirmation'
       OR (r.receipt_origin='verified_employer_email'
           AND nullif(r.gmail_message_id,'') IS NOT NULL)
     )
 )
$function$


-- Function: c360_register_verified_gmail_reply_v1(p_case_key text, p_gmail_message_id text, p_received_at timestamp with time zone, p_kind text, p_evidence_note text)
CREATE OR REPLACE FUNCTION sjm_ops.c360_register_verified_gmail_reply_v1(p_case_key text, p_gmail_message_id text, p_received_at timestamp with time zone, p_kind text, p_evidence_note text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
 c sjm_ops.cases%rowtype;
 ev_id bigint;
 v_prior_status text;
 v_next_status text;
 v_region smallint;
 v_note text;
begin
 if p_case_key is null or p_case_key !~ '^radar[1-6]:' or
    p_gmail_message_id is null or p_gmail_message_id !~ '^[0-9a-f]{16}$' or
    p_kind not in ('human_reply','delivery_failure') or p_kind is null or
    p_received_at is null or p_received_at < now()-interval '180 days'
    or p_received_at > now()+interval '5 minutes' or
    p_evidence_note is null or length(pg_catalog.btrim(p_evidence_note)) not between 16 and 500
 then raise exception 'invalid_verified_email_event_metadata' using errcode='22023';
 end if;
 select * into c from sjm_ops.cases where case_key=p_case_key for update;
 if not found then raise exception 'radar_case_not_found' using errcode='22023'; end if;
 v_region:=((pg_catalog.regexp_match(p_case_key,'^radar([1-6]):'))[1])::smallint;
 v_prior_status:=c.status;
 v_note:=pg_catalog.btrim(p_evidence_note);
 insert into sjm_ops.c360_radar_email_events_v1
    (gmail_message_id,case_key,event_kind,received_at,evidence_note)
 values(p_gmail_message_id,p_case_key,p_kind,p_received_at,v_note)
 on conflict(gmail_message_id,case_key) do nothing returning id into ev_id;
 if ev_id is null then
   return pg_catalog.jsonb_build_object('ok',true,'already_recorded',true,
    'case_key',p_case_key,'radar',v_region,'case_status',c.status,
    'external_submission',false,'external_actions',0);
 end if;
 -- This is only a human communication event, never proof of selection/funding.
 v_next_status:=case when p_kind='human_reply' and c.status='query_sent'
                     then 'response' else c.status end;
 if c.status not in ('rejected','approved','paused') then
   update sjm_ops.cases
    set status=v_next_status,
        last_action=case when c.status='query_sent' then
                     'Gmail '||p_gmail_message_id||' registrado como '||p_kind||
                     '; sin envio ni aprobacion automatica.'
                   else c.last_action end,
        evidence=coalesce(c.evidence,'')|| E'\n'||
          pg_catalog.to_char(p_received_at at time zone 'UTC','YYYY-MM-DD HH24:MI')||
          ' UTC Gmail '||p_gmail_message_id||' '||p_kind||': '||v_note,
        next_action=case when p_kind='delivery_failure'
          then 'Verificar direccion y canal oficial; no reenviar automaticamente.'
          else c.next_action end
    where case_key=p_case_key;
 end if;
 return pg_catalog.jsonb_build_object('ok',true,'already_recorded',false,
  'event_id',ev_id,'case_key',p_case_key,'radar',v_region,
  'prior_status',v_prior_status,'case_status',v_next_status,
  'external_submission',false,'external_actions',0);
end
$function$


-- Function: radar_mundial_bind_verified_followup_v1()
CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_bind_verified_followup_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE n integer;
BEGIN
 IF coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) THEN RETURN '{"status":"paused","matched":0}'; END IF;
 INSERT INTO sjm_ops.radar_mundial_followup_evidence_v1(email_event_id,case_key,application_url,receipt_at,reply_at)
 SELECT e.id,e.case_key,r.application_url,r.received_at,e.received_at
 FROM sjm_ops.c360_radar_email_events_v1 e
 JOIN LATERAL (
  SELECT v.application_url,v.received_at FROM sjm_ops.official_application_receipts_v1 v
  WHERE v.case_key=e.case_key AND v.received_at<=e.received_at
  AND v.gmail_message_id IS DISTINCT FROM e.gmail_message_id
  AND sjm_ops.radar_mundial_followup_proof_v1(v.case_key,v.application_url,e.gmail_message_id,e.received_at)
  ORDER BY v.received_at DESC,v.application_url LIMIT 1
 ) r ON true
 WHERE e.event_kind='human_reply' AND e.received_at<=now()
 AND NOT EXISTS(SELECT 1 FROM sjm_ops.radar_mundial_followup_evidence_v1 x WHERE x.email_event_id=e.id)
 ORDER BY e.received_at,e.id LIMIT 50 ON CONFLICT(email_event_id) DO NOTHING;
 GET DIAGNOSTICS n=ROW_COUNT;
 RETURN jsonb_build_object('status','ok','matched',n,'external_submission',false,'external_followup_sent',false);
END $function$


-- Function: radar_mundial_followup_proof_v1(p_case text, p_url text, p_reply_id text, p_reply_at timestamp with time zone)
CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_followup_proof_v1(p_case text, p_url text, p_reply_id text, p_reply_at timestamp with time zone)
 RETURNS boolean
 LANGUAGE sql
 STABLE
 SET search_path TO ''
AS $function$
 SELECT p_reply_id ~ '^[0-9a-f]{16}$'
 AND p_reply_at<=pg_catalog.now()
 AND EXISTS (SELECT 1 FROM sjm_ops.c360_radar_email_events_v1 e
               WHERE e.case_key=p_case AND e.gmail_message_id=p_reply_id
               AND e.received_at=p_reply_at AND e.event_kind='human_reply')
 AND NOT EXISTS (SELECT 1 FROM sjm_ops.c360_radar_email_events_v1 conflict
                   WHERE conflict.gmail_message_id=p_reply_id AND conflict.case_key<>p_case)
 AND sjm_ops.radar_mundial_receipt_identity_v1(p_case,p_url)
 AND EXISTS (SELECT 1 FROM sjm_ops.official_application_receipts_v1 v
             WHERE v.case_key=p_case AND v.application_url=p_url
             AND v.received_at<p_reply_at AND v.gmail_message_id IS DISTINCT FROM p_reply_id)
$function$


-- Function: radar_mundial_receipt_identity_v1(p_case_key text, p_application_url text)
CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_receipt_identity_v1(p_case_key text, p_application_url text)
 RETURNS boolean
 LANGUAGE sql
 STABLE
 SET search_path TO ''
AS $function$
 SELECT EXISTS (
  SELECT 1 FROM sjm_ops.official_application_receipts_v1 r JOIN sjm_ops.cases c
    ON c.case_key=r.case_key AND c.source_url=r.application_url
  WHERE r.case_key=p_case_key AND r.application_url=p_application_url
    AND r.received_at<=now() AND
    (r.receipt_origin='site_confirmation' OR (r.receipt_origin='verified_employer_email' AND nullif(r.gmail_message_id,'') IS NOT NULL))
 )
$function$


-- Function: receipt_alert_tick_v1()
CREATE OR REPLACE FUNCTION sjm_ops.receipt_alert_tick_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE n int;
BEGIN
  IF NOT pg_try_advisory_xact_lock(9063601473)
  THEN
    RETURN jsonb_build_object('status','busy');
  END IF;
  INSERT INTO sjm_ops.notifications_outbox
    (dedupe_key, project_key, source_key, case_key, message, priority)
  SELECT
    'official-receipt:'||md5(v.case_key||':'||v.application_url),
    c.project_key,
    NULL::text,
    c.case_key,
    'SJM CONTROL 360: comprobante oficial de candidatura registrado. Pendiente decisión de la empresa. Consulte el panel.',
    'high'
  FROM sjm_ops.receipt_followup_delivery_v1 v
  JOIN sjm_ops.cases c ON c.case_key=v.case_key
  CROSS JOIN sjm_ops.receipt_alert_activation_v1 a
  WHERE v.notification_id IS NULL
    AND v.stage='awaiting_response'
    AND c.status IN ('application_sent','response')
    AND v.recorded_at>=a.activated_at
    AND v.received_at>=now()-interval '24 hours'
    AND v.recorded_at<=now() AND v.received_at<=now()
  ORDER BY v.recorded_at LIMIT 10
  ON CONFLICT(dedupe_key) DO NOTHING;
  GET DIAGNOSTICS n=ROW_COUNT;
  RETURN jsonb_build_object(
    'status','ok','new_verified_receipt_alerts',n,
    'visual_display_verified',false,'external_submission',false
  );
END
$function$

