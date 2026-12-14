-- Administrative read-only diagnostic; not a public endpoint or scheduler.
with highwater as (select greatest(
 coalesce((select max(public_form_evidence_request_id) from sjm_ops.application_document_requirements_v1),0),
 coalesce((select max(request_id) from sjm_ops.browser_jobs),0),
 coalesce((select max(request_id) from sjm_ops.c360_browser_submission_evidence_v1),0),
 coalesce((select max(first_request_id) from sjm_ops.c360_external_pulse_transport_v1),0),
 coalesce((select max(request_id) from sjm_ops.c360_external_pulse_transport_v1),0),
 coalesce((select max(external_request_id) from sjm_ops.command_jobs),0),
 coalesce((select max(http_request_id) from sjm_ops.employer_applications),0),
 coalesce((select max(http_request_id) from sjm_ops.kairos_ntfy_backup_events_v1),0),
 coalesce((select max(request_id) from sjm_ops.lever_discovery_cursor_v1),0),
 coalesce((select max(request_id) from sjm_ops.public_checks),0),
 coalesce((select max(pending_request_id) from sjm_ops.public_sources),0),
 coalesce((select max(request_id) from sjm_ops.radar19_detail_checks),0),
 coalesce((select max(request_id) from sjm_ops.radar19_panel_fetches),0),
 coalesce((select max(request_id) from sjm_ops.radar42_fetches),0),
 coalesce((select max(pending_request_id) from sjm_ops.radar_github_state),0),
 coalesce((select max(request_id) from sjm_ops.radar_mundial_api_form_evidence_v1),0),
 coalesce((select max(id) from net.http_request_queue),0),
 coalesce((select max(id) from net._http_response),0)
) as high), q as (select last_value,is_called from net.http_request_queue_id_seq)
select clock_timestamp() as checked_at,pg_postmaster_start_time() as server_started_at,q.last_value,q.is_called,highwater.high,
 case when q.last_value<highwater.high then 'reset_or_regression_detected' when q.last_value=highwater.high and not q.is_called then 'next_id_collision_risk' else 'no_regression_observed' end as state,
 (select count(*) from net.http_request_queue) as queued_http,
 (select count(*) from sjm_ops.browser_jobs where state='waiting') as waiting_browser,
 (select count(*) from sjm_ops.c360_external_pulse_transport_v1 where state='waiting') as waiting_pulse,
 (select count(*) from sjm_ops.public_sources where pending_request_id is not null) as waiting_sources
from q cross join highwater;
