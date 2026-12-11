BEGIN;
CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role;
CREATE SCHEMA vault; CREATE SCHEMA sjm_ops;
CREATE TABLE vault.decrypted_secrets (name text, decrypted_secret text);
INSERT INTO vault.decrypted_secrets VALUES ('sjm_radar_followup_read_token_v1',repeat('t',32));
CREATE TABLE sjm_ops.application_submission_claims_v1 (claim_id uuid PRIMARY KEY,case_key text,application_url text,state text,claimed_at timestamptz);
CREATE TABLE sjm_ops.official_application_receipts_v1 (case_key text,application_url text,role_label text,receipt_origin text,employer_reference text,received_at timestamptz,recorded_at timestamptz);
CREATE TABLE sjm_ops.official_application_receipt_evidence_v1 (claim_id uuid PRIMARY KEY,case_key text,application_url text,role_label text,receipt_origin text,employer_reference text,attempt_started_at timestamptz,received_at timestamptz,recorded_at timestamptz,employer_reference_line text,portal_response_url text,portal_response_method text,portal_page_url text,portal_page_origin text,portal_http_status int,outgoing_post_count int,receipt_marker text,confirmation_text text,receipt_evidence_sha256 text,payload_sha256 text,private_sentinel text DEFAULT 'NEVER_RETURN');
CREATE TABLE sjm_ops.c360_radar_email_events_v1 (gmail_message_id text);
INSERT INTO sjm_ops.application_submission_claims_v1 VALUES
('00000000-0000-4000-8000-000000000888','radar:commercial:ingresos-ypai-motion-performer-co-20261124','https://freelancer.ypai.ai/jobs/openings/motion-performer-co','receipt_verified',now()-interval '5 min'),
('00000000-0000-4000-8000-000000000889','synthetic-other','https://example.invalid/other','receipt_verified',now()-interval '5 min');
INSERT INTO sjm_ops.official_application_receipts_v1
SELECT case_key,application_url,'Motion and Gesture Performer','site_confirmation','YPAI-CI-SYNTH-REV240-008',now()-interval '2 min',now()-interval '1 min'
FROM sjm_ops.application_submission_claims_v1;
INSERT INTO sjm_ops.official_application_receipt_evidence_v1(claim_id,case_key,application_url,role_label,receipt_origin,employer_reference,attempt_started_at,received_at,recorded_at)
SELECT c.claim_id,r.case_key,r.application_url,r.role_label,r.receipt_origin,r.employer_reference,now()-interval '3 min',r.received_at,r.recorded_at
FROM sjm_ops.application_submission_claims_v1 c JOIN sjm_ops.official_application_receipts_v1 r USING(case_key,application_url);
UPDATE sjm_ops.official_application_receipt_evidence_v1
SET employer_reference_line='Application ID: YPAI-CI-SYNTH-REV240-008',
    portal_response_url='https://freelancer.ypai.ai/api/jobs/apply',
    portal_response_method='POST', portal_page_url=application_url,
    portal_page_origin='https://freelancer.ypai.ai', portal_http_status=200,
    outgoing_post_count=1, receipt_marker='Application received',
    confirmation_text='Thank you for applying for Motion and Gesture Performer.',
    receipt_evidence_sha256=repeat('a',64), payload_sha256=repeat('b',64);
INSERT INTO sjm_ops.c360_radar_email_events_v1 VALUES ('aaaaaaaaaaaaaaaa');
\ir radar_followup_receipt_read_candidate_v1.sql
DO $test$
DECLARE a record; b record; x jsonb; token text:=repeat('t',32);
BEGIN
 SELECT * INTO STRICT a FROM sjm_ops.application_submission_claims_v1 WHERE claim_id='00000000-0000-4000-8000-000000000888';
 SELECT * INTO STRICT b FROM sjm_ops.application_submission_claims_v1 WHERE claim_id='00000000-0000-4000-8000-000000000889';
 x:=public.sjm_radar_followup_receipt_read_v1(token,a.claim_id,a.case_key,a.application_url,'b0123456789abcde');
 IF x->>'ok' IS DISTINCT FROM 'true' OR x->>'checked_message_id' IS DISTINCT FROM 'b0123456789abcde'
 OR x->>'contract' IS DISTINCT FROM 'sjm.rev240.exact-receipt-read/1'
 OR x#>>'{receipts,0,employer_reference}' IS DISTINCT FROM 'YPAI-CI-SYNTH-REV240-008' THEN RAISE EXCEPTION 'positive failed: %',x; END IF;
 RAISE NOTICE 'EXACT_RESTART_JSON:%',x;
 IF (x#>'{evidence,0}') ? 'private_sentinel' THEN RAISE EXCEPTION 'unexpected private field'; END IF;
 IF (SELECT count(*) FROM jsonb_object_keys(x#>'{evidence,0}'))<>20 THEN RAISE EXCEPTION 'unexpected evidence shape'; END IF;
 x:=public.sjm_radar_followup_receipt_read_v1(token,b.claim_id,a.case_key,a.application_url,'b0123456789abcde');
 IF x->>'reason' IS DISTINCT FROM 'exact_verified_receipt_missing' THEN RAISE EXCEPTION 'cross claim failed: %',x; END IF;
 x:=public.sjm_radar_followup_receipt_read_v1(token,b.claim_id,b.case_key,b.application_url,'b0123456789abcde');
 IF x->>'reason' IS DISTINCT FROM 'invalid_exact_identity' THEN RAISE EXCEPTION 'foreign fixture failed: %',x; END IF;
 x:=public.sjm_radar_followup_receipt_read_v1(token,a.claim_id,a.case_key,a.application_url,'aaaaaaaaaaaaaaaa');
 IF x->>'reason' IS DISTINCT FROM 'gmail_message_already_present' THEN RAISE EXCEPTION 'duplicate failed: %',x; END IF;
 x:=public.sjm_radar_followup_receipt_read_v1('wrong',a.claim_id,a.case_key,a.application_url,'b0123456789abcde');
 IF x->>'reason' IS DISTINCT FROM 'unauthorized_executor' THEN RAISE EXCEPTION 'credential check failed: %',x; END IF;
 UPDATE sjm_ops.official_application_receipt_evidence_v1 SET attempt_started_at=a.claimed_at WHERE claim_id=a.claim_id;
 x:=public.sjm_radar_followup_receipt_read_v1(token,a.claim_id,a.case_key,a.application_url,'b0123456789abcde');
 IF x->>'reason' IS DISTINCT FROM 'exact_verified_receipt_missing' THEN RAISE EXCEPTION 'equal attempt/claim failed: %',x; END IF;
 UPDATE sjm_ops.official_application_receipt_evidence_v1 SET attempt_started_at=now()-interval '3 min' WHERE claim_id=a.claim_id;
 UPDATE sjm_ops.official_application_receipt_evidence_v1 SET recorded_at=now()+interval '1 min' WHERE claim_id=a.claim_id;
 x:=public.sjm_radar_followup_receipt_read_v1(token,a.claim_id,a.case_key,a.application_url,'b0123456789abcde');
 IF x->>'reason' IS DISTINCT FROM 'exact_verified_receipt_missing' THEN RAISE EXCEPTION 'future evidence failed: %',x; END IF;
 IF has_function_privilege('service_role','public.sjm_radar_followup_receipt_read_v1(text,uuid,text,text,text)','execute') THEN RAISE EXCEPTION 'unexpected runtime grant'; END IF;
END
$test$;
ROLLBACK;
SELECT 'isolated exact reader: 10 assertions passed' AS proof;
