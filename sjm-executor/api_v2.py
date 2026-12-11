"""SJM browser executor: public inspection plus explicitly gated role submissions."""
import json, os, secrets, threading, tempfile, re, hashlib
import sys
# Only this local CLI diagnostic installs a socket-denying audit hook.
_FOLLOWUP_PACKAGE_SELF_TEST = __name__ == "__main__" and sys.argv[1:] == [
    "--self-test-followup-package"
]
if _FOLLOWUP_PACKAGE_SELF_TEST:
    def _deny_self_test_network(event, args):
        if event.startswith("socket."):
            raise RuntimeError("network prohibited in follow-up packaging self-test")
    sys.addaudithook(_deny_self_test_network)

from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from executor import run
from applicant import inspect
from workflow_engine import prepare_workflow
from submit_ypai import apply_ypai_role, ROLE_CONFIG, validate_role_request, clean_person, clean_motion_applicant
from official_receipt_store import persist_official_receipt_from_environment
from test_form import H

lock = threading.Lock()
DIAGNOSTIC = {
    "local_browser": "on_demand",
    "external_form_read_only": "on_demand",
    "checked_utc": None,
}

def internal_followup_preview(claim_id, message_id, *, host_clients=None):
    """Internal-only offline/host entry; never register it as an HTTP route."""
    blocked = {
        "status": "blocked", "reason": "followup_runtime_unconfigured",
        "production_followup_allowed": False, "storage_writes": 0,
        "automatic_retry_allowed": False,
    }
    if host_clients is None:
        return blocked
    rpc = getattr(host_clients, "read_persisted_receipt", None)
    read_message = getattr(host_clients, "read_authenticated_message", None)
    read_profile = getattr(host_clients, "read_authenticated_profile", None)
    if not all(callable(fn) for fn in (rpc, read_message, read_profile)):
        return blocked
    domains = getattr(host_clients, "trusted_sender_domains", ())
    resolver = getattr(host_clients, "sender_dns_resolver", None)
    if (not isinstance(domains, tuple) or not domains
            or any(not isinstance(d, str) or not d.strip() for d in domains)
            or not callable(resolver)):
        return blocked
    try:
        from diagnostics.rev240_deployed_receipt_followup import (
            GmailReplyIdentityAdapter, FollowupBlocked,
        )
        from diagnostics.rev240_exact_followup_adapter import resume_exact_reader
    except ImportError:
        return blocked
    identity = GmailReplyIdentityAdapter(
        read_message, read_profile, trusted_sender_domains=domains, dnsfunc=resolver,
    )
    try:
        candidate = resume_exact_reader(rpc, claim_id, message_id, identity)
    except FollowupBlocked:
        return dict(blocked, reason="followup_exact_proof_unavailable")
    if (candidate.get("production_followup_allowed") is not False
            or candidate.get("storage_writes") != 0):
        return dict(blocked, reason="followup_preview_safety_boundary")
    # Keep even secure internal preview output free of mail body metadata,
    # employer reference, sender, profile, credentials and upstream detail.
    return {"status": "read_only_followup_candidate",
            "production_followup_allowed": False, "storage_writes": 0,
            "automatic_retry_allowed": False}


def submission_outcome_uncertain(exc=None):
    result = {
        "error": "submission_outcome_uncertain",
        "status": "submission_uncertain",
        "submitted": None,
        "confirmed": False,
        "automatic_retry_allowed": False,
        "required_action": "reconcile_official_receipt_before_any_retry",
    }
    if exc is not None:
        result["type"] = type(exc).__name__
    return result

def normalize_role_result(result):
    """An attempted click is not proof; ambiguous outcomes must not be retried."""
    if not isinstance(result, dict):
        return submission_outcome_uncertain()
    attempted = result.get("attempted_submit")
    if (attempted is True and result.get("confirmed") is True
            and result.get("status") == "application_received"
            and result.get("confirmation_marker") in
                ("application received", "thank you for applying")
            and type(result.get("outgoing_post_count")) is int
            and result["outgoing_post_count"] == 1
            and result.get("receipt_visible_after_click") is True
            and type(result.get("receipt_http_status")) is int
            and 200 <= result["receipt_http_status"] < 300):
        return dict(result, submitted=True, automatic_retry_allowed=False)
    if attempted is False and result.get("confirmed") is False and str(result.get("status","")).startswith("blocked_"):
        return dict(result, submitted=False, automatic_retry_allowed=False)
    return dict(result, **submission_outcome_uncertain())

def release_commit():
    """Validated build identity for comparing GitHub to the running service.

    No environment credentials or untrusted upstream values are disclosed.
    Missing or invalid Render metadata never becomes proof of deployment.
    """
    sha = os.environ.get("RENDER_GIT_COMMIT", "")
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else "unversioned"

def approved_case_keys():
    raw = os.environ.get("YPAI_APPROVED_CASES", "")
    return {x.strip() for x in raw.split(",") if x.strip()}

def boot_diagnostic():
    """Execute Chromium in production, but NEVER submit a real external application."""
    from datetime import datetime, timezone
    try:
        with tempfile.TemporaryDirectory() as d:
            a = run("http://127.0.0.1:8765/", d + "/navigation.json")
            b = run("http://127.0.0.1:8765/", d + "/submission.json", submit=True)
        DIAGNOSTIC["local_browser"] = (
            "pass" if (a.get("forms", 0) > 0 and b.get("submitted")
                       and b.get("confirmation") == "RECIBIDO") else "failed"
        )
    except Exception as exc:
        DIAGNOSTIC["local_browser"] = "error:" + type(exc).__name__
    try:
        a = inspect("https://jobs.lever.co/weloglobal/54157634-2cb4-4073-a1e6-4b51f3d411fd/apply")
        DIAGNOSTIC["external_form_read_only"] = (
            "pass" if (a.get("form_fields_total", 0) > 0 and not a.get("submitted"))
            else "failed"
        )
    except Exception as exc:
        DIAGNOSTIC["external_form_read_only"] = "error:" + type(exc).__name__
    try:
        y = inspect("https://freelancer.ypai.ai/jobs/openings/text-annotator-co")
        DIAGNOSTIC["ypai_public_form"] = (
            "pass" if (y.get("form_fields_total", 0) >= 5
                       and y.get("consent_or_captcha_present")
                       and not y.get("submitted")) else "failed"
        )
    except Exception as exc:
        DIAGNOSTIC["ypai_public_form"] = "error:" + type(exc).__name__
    DIAGNOSTIC["checked_utc"] = datetime.now(timezone.utc).isoformat()
    print("SJM browser production boot diagnostic", json.dumps(DIAGNOSTIC), flush=True)

PULSE_FOCI = frozenset((
    "computador_donacion_definitiva", "empleo_y_postulaciones",
    "patrocinios", "financiacion_no_reembolsable",
    "clientes_e_ingresos", "alianzas",
))

def readonly_pulse_receipt(data):
    """ACK authenticated transport of a radar pulse, NOT any external action."""
    if not isinstance(data, dict) or set(data) != {"slot_start", "focus_key", "signal_count", "read_only"}:
        raise ValueError("pulse_fields_invalid")
    slot, focus, count = data["slot_start"], data["focus_key"], data["signal_count"]
    if not isinstance(slot, str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:00Z", slot):
        raise ValueError("pulse_slot_invalid")
    if focus not in PULSE_FOCI or type(count) is not int or not 0 <= count <= 64 or data["read_only"] is not True:
        raise ValueError("pulse_policy_invalid")
    checksum = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {
        "received": True, "ack_id": checksum, "slot_start": slot, "focus_key": focus,
        "signal_count": count, "transport": "authenticated_http_post",
        "external_action_executed": False, "employer_submission": False,
        "ack_scope": "signal_transport_only"
    }


# Each pulse may perform ONE bounded, credential-free GET to an EXISTING
# exact public SJM source. This is site monitoring, not research completion,
# account access, an employment application, or permission to submit.
# Do NOT accept URL input from the pulse client.
PULSE_VETTED_READS = {
    "empleo_y_postulaciones": (
        "spe-colombia-public-offer",
        "https://personas.serviciodeempleo.gov.co/detalle_oferta.aspx?proceso_id=7&sede_id=1626514975",
    ),
    "financiacion_no_reembolsable": (
        "tools-competition-2027-rules",
        "https://tools-competition.org/27-official-rules/",
    ),
    "alianzas": (
        "techstars-accelerators",
        "https://www.techstars.com/accelerators",
    ),
    "clientes_e_ingresos": (
        "getonbrd-public-remote-listing",
        "https://www.getonbrd.com/jobs/operations-management/asistente-operativo-primera-milla-enviame-remote",
    ),
}

class _NoRedirect(HTTPRedirectHandler):
    """Avoid following external redirects, including private destinations."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def read_vetted_public_source(focus):
    """Fetch at most 8192 bytes; never send a form, cookie, token or personal data."""
    selected = PULSE_VETTED_READS.get(focus)
    if selected is None:
        return {"status": "no_vetted_source", "read_only_executed": False,
                "employer_submission": False}
    key, url = selected
    try:
        opener = build_opener(_NoRedirect)
        req = Request(url, method="GET",
                      headers={"Accept": "text/html", "User-Agent": "SJMControl360-PublicRead/1.0"})
        with opener.open(req, timeout=6) as response:
            status = int(response.status)
            content_type = response.headers.get("Content-Type", "").lower()
            if status != 200 or "text/html" not in content_type:
                return {"status": "source_not_html_200", "source_key": key,
                        "http_status": status, "read_only_executed": False,
                        "employer_submission": False}
            sample = response.read(8192)
        if not sample:
            return {"status": "empty_source", "source_key": key,
                    "read_only_executed": False, "employer_submission": False}
        return {"status": "read_ok", "source_key": key, "source_url": url,
                "http_status": 200, "method": "GET", "bytes_sampled": len(sample),
                "content_sha256": hashlib.sha256(sample).hexdigest(),
                "read_only_executed": True, "employer_submission": False}
    except HTTPError as exc:
        return {"status": "http_error", "source_key": key,
                "http_status": int(exc.code), "read_only_executed": False,
                "employer_submission": False}
    except (URLError, OSError, TimeoutError, ValueError) as exc:
        return {"status": "source_unavailable", "source_key": key,
                "error_class": type(exc).__name__, "read_only_executed": False,
                "employer_submission": False}

class API(BaseHTTPRequestHandler):
    def reply(self, status, body):
        # The runtime Git SHA distinguishes a repaired browser adapter from a
        # previously failing release. Never trust a version supplied by a job site.
        if self.path.split("?", 1)[0] == "/jobs/prepare" and status in (200, 502) and isinstance(body, dict):
            body = {**body, "adapter_version": release_commit()}
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        try:
            # A peer may disconnect while headers are being written, not only
            # during the response body. Treat both cases as undelivered.
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # The client disconnected after the response was prepared. This is
            # not proof that the client received an ACK or completed an action.
            print(json.dumps({"event": "browser_http_client_disconnected",
                              "route": self.path.split("?", 1)[0],
                              "status": status, "ack_delivered": False}), flush=True)
            return
        # Structured, secret-free response evidence for Render/Supabase correlation.
        # Never log headers, payloads, query strings, or personal data.
        route = self.path.split("?", 1)[0]
        if route in {"/healthz", "/self-test", "/jobs/inspect", "/jobs/draft", "/jobs/prepare", "/jobs/submit-ypai", "/jobs/submit-ypai-role"}:
            # Correlate only a bounded opaque identifier, never a token or request body.
            # The caller must pass the same request_id used in its Supabase ACK.
            raw_id = self.headers.get("X-Request-ID", "")
            request_id = raw_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", raw_id) else None
            print(json.dumps({"event": "browser_http_response", "route": route,
                              "status": status, "request_id": request_id,
                              "submitted": False if route in {"/jobs/inspect", "/jobs/draft", "/jobs/prepare", "/self-test"} else None}), flush=True)

    def log_message(self, format, *args):
        pass

    def authorized(self):
        presented = self.headers.get("Authorization", "")
        tokens = (os.environ.get("EXECUTOR_TOKEN", ""), os.environ.get("INSPECTOR_TOKEN", ""))
        return any(
            bool(token) and secrets.compare_digest(presented, "Bearer " + token)
            for token in tokens
        )

    def authorized_executor(self):
        """Only the executor secret grants browser drafting / local self-tests."""
        token = os.environ.get("EXECUTOR_TOKEN", "")
        return bool(token) and secrets.compare_digest(
            self.headers.get("Authorization", ""), "Bearer " + token
        )

    def authorized_draft_only(self):
        """One independent secret permits only network-isolated draft previews.

        This secret is deliberately NOT accepted for /jobs/draft, /self-test,
        employer submissions or inspector-only routes. Existing executor and
        inspector credentials retain their original scopes.
        """
        token = os.environ.get("C360_DRAFT_ONLY_TOKEN", "")
        return bool(token) and len(token) >= 40 and secrets.compare_digest(
            self.headers.get("Authorization", ""), "Bearer " + token
        )

    def authorized_for_job(self):
        """Read-only INSPECTOR may preview URL-only; draft token is prepare-only.

        Requests carrying 'fields' to /jobs/prepare are gated separately,
        before the browser starts. They NEVER submit or persist to employers.
        """
        if self.path == "/self-test":
            token = os.environ.get("SELF_TEST_TOKEN", "")
            return self.authorized_executor() or (bool(token) and secrets.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + token
            ))
        if self.path == "/jobs/prepare":
            return self.authorized() or self.authorized_draft_only()
        if self.path == "/jobs/inspect":
            return self.authorized()
        return self.authorized_executor()

    def authorized_submission(self):
        token = os.environ.get("SUBMISSION_TOKEN", "")
        return bool(token) and secrets.compare_digest(
            self.headers.get("Authorization", ""), "Bearer " + token
        )

    def parse_json(self, max_bytes=12000):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (ValueError, TypeError):
            raise ValueError("bad_length")
        if length < 0 or length > max_bytes:
            raise ValueError("payload_too_large")
        body = self.rfile.read(length).decode("utf-8")
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError("object_required")
        return data

    def do_HEAD(self):
        # A health probe can disconnect before headers are flushed.
        # Never mistake a broken socket for an application/job failure.
        try:
            if self.path == "/healthz":
                self.send_response(200)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
        except (BrokenPipeError, ConnectionResetError):
            print(json.dumps({"event": "browser_http_client_disconnected",
                              "route": self.path.split("?", 1)[0],
                              "method": "HEAD", "ack_delivered": False}), flush=True)
            return

    def do_GET(self):
        if self.path in ("/radar-mundial", "/radar-mundial/", "/radar-mundial/app.js"):
            is_script = self.path == "/radar-mundial/app.js"
            file_name = "radar_panel.mjs" if is_script else "radar_panel.html"
            try:
                with open(os.path.join(os.path.dirname(__file__), file_name), "rb") as src:
                    payload = src.read()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8" if is_script else "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src https://dfqjwlsgqetyxdrsuviy.supabase.co; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.path == "/healthz":
            approvals = approved_case_keys()
            return self.reply(200, {
                "service": "sjm-playwright-executor",
                "status": "ready",
                "version": "autonomy-prepare-workflow-v1",
                "release_commit": release_commit(),
                "external_submission": "disabled_without_exact_case_approval",
                "approved_case_count": len(approvals),
                "ypai_role_allowlist": sorted(ROLE_CONFIG),
                "supabase": "queue_driven_external",
                "diagnostic": DIAGNOSTIC,
            })
        return self.reply(404, {"error": "not_found"})

    def do_POST(self):
        if self.path == "/signals/pulse":
            if not self.authorized():
                return self.reply(401, {"error": "unauthorized"})
            try:
                pulse = self.parse_json(max_bytes=512)
                ack = readonly_pulse_receipt(pulse)
                # ACK remains transport-only; a separately verified GET result is
                # never interpreted as an application, grant or completed case.
                ack["public_read_probe"] = read_vetted_public_source(pulse["focus_key"])
                return self.reply(200, ack)
            except (ValueError, json.JSONDecodeError) as exc:
                return self.reply(400, {"error": "invalid_readonly_pulse", "details": str(exc)[:100]})

        known = (
            "/self-test", "/jobs/inspect", "/jobs/draft", "/jobs/prepare",
            "/jobs/submit-ypai", "/jobs/submit-ypai-role",
        )
        if self.path not in known:
            return self.reply(404, {"error": "not_found"})

        # Historical Data Annotator endpoint remains permanently closed.
        if self.path == "/jobs/submit-ypai":
            if not self.authorized_submission():
                return self.reply(401, {"error": "unauthorized"})
            return self.reply(
                410,
                {"error": "application_already_submitted", "duplicate_prevented": True},
            )

        if self.path == "/jobs/submit-ypai-role":
            if not self.authorized_submission():
                return self.reply(401, {"error": "unauthorized"})
            try:
                params = self.parse_json()
            except (ValueError, json.JSONDecodeError) as exc:
                return self.reply(400, {"error": "invalid_request", "details": str(exc)[:110]})
            allowed = {
                "role_slug", "case_key", "name", "email", "country",
                "privacy_consent", "contributor_agreement",
            }
            if set(params) - allowed:
                return self.reply(400, {"error": "unsupported_parameters"})
            case_key = params.get("case_key")
            if not isinstance(case_key, str) or case_key not in approved_case_keys():
                return self.reply(403, {
                    "error": "case_not_explicitly_approved",
                    "submitted": False,
                })
            # The runner now contains the durable Supabase claim bridge.
            # Keep this route off by default until authenticated live preflight
            # and the final reviewed form have been independently verified.
            # Enabling this transport does NOT bypass the runner's mandatory
            # one-time database reservation or authorize any other role.
            if (params.get("role_slug") == "motion-performer-co"
                    and os.environ.get("C360_MOTION_LIVE_ROUTE_ENABLED", "") != "1"):
                return self.reply(403, {
                    "error": "durable_claim_and_exact_approval_required",
                    "submitted": False,
                })
            # Validate the known pre-execution errors separately. Exceptions
            # once the runner starts cannot safely be called "not submitted".
            try:
                validate_role_request(params.get("role_slug"), case_key)
                validator = clean_motion_applicant if params.get("role_slug") == "motion-performer-co" else clean_person
                validator(params.get("name"), params.get("email"), params.get("country"),
                          params.get("privacy_consent"), params.get("contributor_agreement"))
            except (ValueError, TypeError) as exc:
                code = 410 if str(exc) == "application_already_submitted" else 400
                return self.reply(code, {"error": str(exc), "submitted": False})
            if not lock.acquire(blocking=False):
                return self.reply(429, {"error": "busy"})
            try:
                result = apply_ypai_role(
                    params.get("role_slug"),
                    case_key,
                    params.get("name"),
                    params.get("email"),
                    params.get("country"),
                    params.get("privacy_consent"),
                    params.get("contributor_agreement"),
                )
                receipt_payload = result.pop("_verified_receipt_payload", None) if isinstance(result, dict) else None
                outcome = normalize_role_result(result)
                if outcome.get("submitted") is True:
                    outcome.update(persist_official_receipt_from_environment(receipt_payload))
                return self.reply(502 if outcome["submitted"] is None else 200, outcome)
            except Exception as exc:
                print("role submission outcome uncertain:" + type(exc).__name__, flush=True)
                return self.reply(502, submission_outcome_uncertain(exc))
            finally:
                lock.release()

        if not self.authorized_for_job():
            return self.reply(401, {"error": "unauthorized"})
        try:
            params = None
            if self.path != "/self-test":
                params = self.parse_json()
        except (ValueError, json.JSONDecodeError) as exc:
            return self.reply(400, {"error": "invalid_request", "details": str(exc)[:110]})
        # The read-only bridge is intentionally allowed to use /jobs/prepare
        # ONLY with the exact URL-only payload. It cannot fill any fields.
        # Check before acquiring the browser lock or opening the external page.
        if (self.path == "/jobs/prepare" and
                not (self.authorized_executor() or self.authorized_draft_only())
                and (not isinstance(params, dict) or set(params) != {"url"})):
            return self.reply(403, {
                "error": "executor_token_required_for_fields", "submitted": False,
            })
        if not lock.acquire(blocking=False):
            return self.reply(429, {"error": "busy"})
        try:
            if self.path == "/self-test":
                with tempfile.TemporaryDirectory() as d:
                    navigation = run("http://127.0.0.1:8765/", d + "/navigation.json")
                    submission = run("http://127.0.0.1:8765/", d + "/submission.json", submit=True)
                    return self.reply(200, {"navigation": navigation, "form": submission,
                                            "inspection_kind": "self_test",
                                            "submitted": False,
                                            "external_submission": False,
                                            "simulated_local_form_submission": bool(submission.get("submitted"))})
            if not isinstance(params.get("url"), str):
                return self.reply(400, {"error": "url_required"})
            allowed = {"url"} if self.path == "/jobs/inspect" else {"url", "fields"}
            if set(params) - allowed:
                return self.reply(400, {"error": "unsupported_parameters"})
            if self.path == "/jobs/prepare":
                return self.reply(200, prepare_workflow(params["url"], params.get("fields", {})))
            result = inspect(params["url"], fields=params.get("fields", {}))
            return self.reply(200, result)
        except (ValueError, json.JSONDecodeError) as exc:
            return self.reply(400, {"error": "invalid_request", "details": str(exc)[:110]})
        except Exception as exc:
            print("browser runner failed:" + type(exc).__name__, flush=True)
            return self.reply(502, {"error": "browser_execution_failed", "type": type(exc).__name__})
        finally:
            lock.release()

def isolated_runtime_self_test(port):
    """Optional local-only HTTP proof; never exports a runtime credential."""
    token = os.environ.get("SELF_TEST_TOKEN") or os.environ.get("EXECUTOR_TOKEN")
    outcome = {"event": "executor_local_runtime_self_test", "release_commit": release_commit(),
               "external_submission": False, "passed": False}
    if not token:
        outcome["reason"] = "missing_authorized_credential"
    else:
        try:
            opener = build_opener(ProxyHandler({}), _NoRedirect())
            request = Request(f"http://127.0.0.1:{port}/self-test", data=b"{}",
                              headers={"Authorization": "Bearer " + token,
                                       "Content-Type": "application/json",
                                       "X-Request-ID": "runtime-local-self-test"}, method="POST")
            with opener.open(request, timeout=90) as response:
                payload = json.loads(response.read(32768))
                outcome["passed"] = (
                    response.status == 200 and payload.get("inspection_kind") == "self_test"
                    and payload.get("navigation", {}).get("forms") == 1
                    and payload.get("navigation", {}).get("submitted") is False
                    and payload.get("form", {}).get("confirmation") == "RECIBIDO"
                    and payload.get("simulated_local_form_submission") is True
                    and payload.get("submitted") is False
                    and payload.get("external_submission") is False
                )
                outcome["reason"] = "verified_local_receipt" if outcome["passed"] else "invalid_local_receipt"
        except Exception as exc:
            outcome["reason"] = type(exc).__name__
    print(json.dumps(outcome), flush=True)
    return outcome

if __name__ == "__main__":
    if _FOLLOWUP_PACKAGE_SELF_TEST:
        from diagnostics.rev240_deployed_receipt_followup import GmailReplyIdentityAdapter
        from diagnostics.rev240_exact_followup_adapter import resume_exact_reader
        if not (callable(GmailReplyIdentityAdapter) and callable(resume_exact_reader)):
            raise SystemExit("follow-up package incomplete")
        outcome = internal_followup_preview(None, None)
        if outcome != {
            "status": "blocked", "reason": "followup_runtime_unconfigured",
            "production_followup_allowed": False, "storage_writes": 0,
            "automatic_retry_allowed": False,
        }:
            raise SystemExit("unsafe follow-up packaging diagnostic")
        print(json.dumps(outcome), flush=True)
        raise SystemExit(0)
    demo = ThreadingHTTPServer(("127.0.0.1", 8765), H)
    threading.Thread(target=demo.serve_forever, daemon=True).start()
    if os.environ.get("RUN_BOOT_DIAGNOSTIC", "0") == "1":
        threading.Thread(target=boot_diagnostic, daemon=True).start()
    api = ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), API)
    if os.environ.get("RUN_LOCAL_SELF_TEST", "0") == "1":
        threading.Thread(target=isolated_runtime_self_test, args=(api.server_port,), daemon=True).start()
    api.serve_forever()
