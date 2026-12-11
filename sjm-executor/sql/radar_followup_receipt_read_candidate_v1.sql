-- Proposed only. No mail permissions or production SELECT grants are included.
CREATE OR REPLACE FUNCTION public.sjm_radar_followup_receipt_read_v1(
  p_secret text,p_claim uuid,p_case text,p_url text,p_message_id text
) RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO ''
AS $function$
DECLARE secret text; bundle jsonb;
BEGIN
  SELECT decrypted_secret INTO secret FROM vault.decrypted_secrets
  WHERE name='sjm_radar_followup_read_token_v1' LIMIT 1;
  IF secret IS NULL OR length(secret)<32 OR p_secret IS NULL OR length(p_secret)>512
     OR pg_catalog.sha256(pg_catalog.convert_to(secret,'UTF8'))
        <>pg_catalog.sha256(pg_catalog.convert_to(p_secret,'UTF8'))
  THEN RETURN jsonb_build_object('ok',false,'reason','unauthorized_executor'); END IF;
  IF p_claim IS NULL OR p_case IS DISTINCT FROM 'radar:commercial:ingresos-ypai-motion-performer-co-20261124'
     OR p_url IS DISTINCT FROM 'https://freelancer.ypai.ai/jobs/openings/motion-performer-co'
     OR p_message_id IS NULL OR p_message_id !~ '^[0-9a-f]{16}$'
  THEN RETURN jsonb_build_object('ok',false,'reason','invalid_exact_identity'); END IF;
  IF EXISTS(SELECT 1 FROM sjm_ops.c360_radar_email_events_v1 x WHERE x.gmail_message_id=p_message_id)
  THEN RETURN jsonb_build_object('ok',false,'reason','gmail_message_already_present'); END IF;
  SELECT jsonb_build_object('ok',true, 'contract','sjm.rev240.exact-receipt-read/1', 'checked_message_id',p_message_id,
    'claims',jsonb_build_array(jsonb_build_object('claim_id',c.claim_id,'case_key',c.case_key,'application_url',c.application_url,'state',c.state,'claimed_at',c.claimed_at)),
    'receipts',jsonb_build_array(jsonb_build_object('case_key',r.case_key,'application_url',r.application_url,'role_label',r.role_label,'receipt_origin',r.receipt_origin,'employer_reference',r.employer_reference,'received_at',r.received_at,'recorded_at',r.recorded_at)),
    'evidence',jsonb_build_array(jsonb_build_object(
      'claim_id',e.claim_id,
      'case_key',e.case_key,
      'application_url',e.application_url,
      'role_label',e.role_label,
      'receipt_origin',e.receipt_origin,
      'employer_reference',e.employer_reference,
      'employer_reference_line',e.employer_reference_line,
      'attempt_started_at',e.attempt_started_at,
      'received_at',e.received_at,
      'portal_response_url',e.portal_response_url,
      'portal_response_method',e.portal_response_method,
      'portal_page_url',e.portal_page_url,
      'portal_page_origin',e.portal_page_origin,
      'portal_http_status',e.portal_http_status,
      'outgoing_post_count',e.outgoing_post_count,
      'receipt_marker',e.receipt_marker,
      'confirmation_text',e.confirmation_text,
      'receipt_evidence_sha256',e.receipt_evidence_sha256,
      'payload_sha256',e.payload_sha256,
      'recorded_at',e.recorded_at
    )), 'existing_events','[]'::jsonb)
  INTO bundle
  FROM sjm_ops.application_submission_claims_v1 c
  JOIN sjm_ops.official_application_receipts_v1 r ON r.case_key=c.case_key AND r.application_url=c.application_url
  JOIN sjm_ops.official_application_receipt_evidence_v1 e ON e.claim_id=c.claim_id AND e.case_key=c.case_key AND e.application_url=c.application_url
  WHERE c.claim_id=p_claim AND c.case_key=p_case AND c.application_url=p_url AND c.state='receipt_verified'
    AND r.receipt_origin='site_confirmation' AND e.employer_reference=r.employer_reference
    AND e.received_at=r.received_at AND e.role_label=r.role_label
    AND e.attempt_started_at>=c.claimed_at AND e.received_at>e.attempt_started_at
    AND r.recorded_at>=r.received_at AND e.recorded_at>=e.received_at
    AND r.recorded_at<=pg_catalog.now() AND e.recorded_at<=pg_catalog.now();
  RETURN coalesce(bundle,jsonb_build_object('ok',false,'reason','exact_verified_receipt_missing'));
END
$function$;
REVOKE ALL ON FUNCTION public.sjm_radar_followup_receipt_read_v1(text,uuid,text,text,text)
FROM PUBLIC, anon, authenticated, service_role;
-- No runtime grant until there is a separately authorized transport and an exact Gmail adapter.
