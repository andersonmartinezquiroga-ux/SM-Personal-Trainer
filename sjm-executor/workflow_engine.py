"""SJM CONTROL 360: a bounded, truthful browser workflow prepare stage.

This runs on the user's OWN Playwright/Render service. It performs inspection,
and optional non-submitted DOM filling on separately allowlisted portals. It
never clicks Submit, accepts conditions, supplies passwords, solves CAPTCHA,
or claims receipt from the employer. The next action must be explicit.
"""
import re
import hashlib
import json
from applicant import inspect, checked_url

SAFE_FIELD_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,89}$")
UNSAFE_FIELD_NAMES = (
    "password", "passcode", "otp", "token", "captcha",
    "creditcard", "cardnumber", "cvv", "terms", "consent",
    "agreement", "privacy", "ssn", "documentid",
    # Never auto-fill identity, financial, authentication or legal-signature
    # fields, even in an offline draft. They require direct owner handling.
    "passport", "nationalid", "governmentid", "identitynumber",
    "documentnumber", "dateofbirth", "birthdate", "bankaccount",
    "accountnumber", "routingnumber", "iban", "swiftcode",
    "apikey", "secretkey", "signature", "securityquestion",
    "securityanswer",
    # Latin-American / Spanish and international equivalents of identity,
    # banking, legal consent and login data: these NEVER belong in an
    # automated draft even when the browser itself is network isolated.
    "cedula", "pasaporte", "documentoidentidad", "numerodocumento",
    "fechanacimiento", "cuentabancaria", "numerocuenta",
    "numerotarjeta", "tarjetacredito", "tarjetadebito",
    "codigoseguridad", "codigoverificacion", "codigoautenticacion",
    "contrasena", "claveacceso", "clavepersonal", "claveusuario",
    "firma", "aceptoterminos", "aceptocondiciones", "autorizaciondatos",
    "habeasdata", "consentimiento", "terminosycondiciones",
    "socialsecurity", "nationalinsurance", "taxidentifier", "taxnumber"
)
UNSAFE_EXACT_FIELD_NAMES = frozenset((
    "pin", "dob", "cvc", "dni", "nie", "rut", "nit", "cpf",
    "cuit", "cuil", "rfc", "nif", "nss", "ssn", "sin",
    "taxid", "acepto", "aceptar", "autorizar", "clave",
))

def _safe_fields(value):
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > 12:
        raise ValueError("invalid_workflow_fields")
    clean = {}
    for k, v in value.items():
        if not isinstance(k, str) or not SAFE_FIELD_NAME.fullmatch(k):
            raise ValueError("unsafe_workflow_field_name")
        key = re.sub(r"[^a-z]", "", k.lower())
        if key in UNSAFE_EXACT_FIELD_NAMES or any(
            part in key for part in UNSAFE_FIELD_NAMES
        ):
            raise ValueError("owner_consent_or_credentials_required")
        if not isinstance(v, str) or not 1 <= len(v) <= 300:
            raise ValueError("invalid_workflow_field_value")
        clean[k] = v
    return clean

def _reviewed_radio_group(url, metadata, required):
    """Recognize only the observed YPAI Spanish-video radio group.

    Do not relax duplicate checks for other fields, forms, or changed labels.
    This is metadata classification only, never consent or submission.
    """
    if url != "https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co":
        return False
    if not isinstance(metadata, list) or not isinstance(required, list):
        return False
    expected = {"Yes, Spanish is my first language", "No, Spanish is not my first language"}
    for rows, require_flag in ((metadata, True), (required, False)):
        if any(not isinstance(x, dict) or not isinstance(x.get("name"), str)
               or not x["name"].strip() for x in rows):
            return False
        group = [x for x in rows if x["name"] == "l1"]
        other = [x["name"] for x in rows if x["name"] != "l1"]
        if len(other) != len(set(other)) or len(group) != 2:
            return False
        if any(x.get("type") != "radio" or x.get("identity") != "name"
               or x.get("visible") is not True or x.get("enabled") is not True
               or x.get("custom_choice") is not False
               or (require_flag and x.get("required") is not True)
               or not isinstance(x.get("label"), str) for x in group):
            return False
        if {x["label"] for x in group} != expected:
            return False
    return True


YPAI_SPANISH_VIDEO_URL = "https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co"
YPAI_SPANISH_VIDEO_CASE_KEY = "radar3:employment:ypai-spanish-conversation-video-co-20261125"
YPAI_SPANISH_VIDEO_DRAFT_FIELDS = frozenset(("education_level", "years_experience"))
YPAI_SPANISH_VIDEO_DRAFT_FIELDS_SHA256 = "324d9b149e4fdd1977e4b14575b3335527ef2d67ec972b8a22a73fefdb8c3e0e"

def _validate_draft_context(url, fields, context):
    """Bind an offline draft to its exact case, URL and reviewed source revisions."""
    if context is None:
        return None
    expected = {
        "case_key", "official_url", "source_revision",
        "source_inspection_job_id", "form_inspection_job_id",
    }
    if not isinstance(context, dict) or set(context) != expected:
        raise ValueError("invalid_draft_source_context")
    if (url != YPAI_SPANISH_VIDEO_URL
            or context.get("official_url") != url
            or context.get("case_key") != YPAI_SPANISH_VIDEO_CASE_KEY):
        raise ValueError("draft_source_case_url_mismatch")
    for key in ("source_revision", "source_inspection_job_id", "form_inspection_job_id"):
        if type(context.get(key)) is not int or context[key] < 1:
            raise ValueError("invalid_draft_source_revision")
    if not fields or not set(fields).issubset(YPAI_SPANISH_VIDEO_DRAFT_FIELDS):
        raise ValueError("draft_fields_not_authorized_for_case")
    digest = hashlib.sha256(json.dumps(
        fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")).hexdigest()
    if (context["source_revision"] != 5
            or context["source_inspection_job_id"] != 2610
            or context["form_inspection_job_id"] != 4699
            or digest != YPAI_SPANISH_VIDEO_DRAFT_FIELDS_SHA256):
        raise ValueError("draft_values_or_source_revision_mismatch")
    return {
        "case_key": context["case_key"],
        "official_url": context["official_url"],
        "source_revision": context["source_revision"],
        "source_inspection_job_id": context["source_inspection_job_id"],
        "form_inspection_job_id": context["form_inspection_job_id"],
        "field_names": sorted(fields),
        "fields_sha256": digest,
        "context_match_verified": True,
    }


def _document_blockers(public, metadata):
    """Check upload requirements independently of text-field readback.
    This workflow has no attachment payload or authenticated local file proof.
    Never treat a file input's name, text value or untrusted metadata as an annex.
    """
    file_names = set()
    required_files = set()
    malformed = False
    if isinstance(metadata, list):
        for row in metadata:
            if isinstance(row, dict) and row.get("type") == "file":
                name = row.get("name")
                if not isinstance(name, str) or not name.strip():
                    malformed = True
                    continue
                file_names.add(name)
                if row.get("required") is True:
                    required_files.add(name)
    documents = public.get("document_requirements")
    if documents is None:
        malformed = malformed or bool(file_names)
        documents = []
    elif not isinstance(documents, list):
        malformed = True
        documents = []
    seen = set()
    explicit_required = set()
    for row in documents:
        if not isinstance(row, dict):
            malformed = True
            continue
        name = row.get("field_name")
        if (not isinstance(name, str) or not name.strip()
                or type(row.get("required")) is not bool or name in seen):
            malformed = True
            continue
        seen.add(name)
        file_names.add(name)
        if row["required"]:
            explicit_required.add(name)
    if required_files - explicit_required:
        malformed = True
    required_files.update(explicit_required)
    # Custom upload widgets (e.g. Lever) may lack a named HTML file input.
    if public.get("required_file_upload") is True and not required_files:
        malformed = True
    if public.get("required_cv") is True and not required_files:
        malformed = True
    return file_names, sorted(required_files), malformed


def prepare_workflow(url, requested_fields=None, draft_context=None):
    """Return public evidence + staged instructions without false submission."""
    checked_url(url)  # strict allowlisted HTTPS origin/path before any browser call
    fields = _safe_fields(requested_fields)
    draft_source = _validate_draft_context(url, fields, draft_context)
    public = inspect(url, fields=fields)
    if public.get("submitted") is not False:
        raise ValueError("unexpected_external_submission_flag")
    summary = public.get("adapter_summary") or {}
    if not isinstance(summary, dict):
        summary = {}
    # The Tusclases public wizard exposes only a partial step at a time.
    # An empty required-fields list from a snapshot is not completion proof.
    partial_wizard = summary.get("adapter") == "tusclases_teacher_wizard_readonly"
    filled = public.get("filled_field_names") or []
    if not isinstance(filled, list):
        raise ValueError("invalid_draft_evidence")
    # Only explicitly requested fields read back in a network-isolated draft count.
    filled = list(dict.fromkeys(x for x in filled if isinstance(x,str) and x in fields)) if public.get("draft_offline") is True else []
    file_names, required_documents, document_metadata_incomplete = _document_blockers(public, public.get("fields"))
    filled = [x for x in filled if x not in file_names]
    missing = [x for x in fields if x not in filled]
    public["draft_verification"] = {"requested_field_names":list(fields),
        "verified_field_names":filled,"missing_field_names":missing,
        "all_requested_fields_verified":bool(fields) and not missing,
        "offline":public.get("draft_offline") is True,"persisted_externally":False}
    # A verified subset is never equivalent to a fully completed form.
    required = public.get("required_fields")
    unknown = public.get("unidentified_required_count")
    required_names = sorted(set(x["name"] for x in required if isinstance(x,dict) and isinstance(x.get("name"),str) and x["name"])) if isinstance(required,list) else []
    pending_required = sorted(set(x for x in required_names if x not in filled) | set(required_documents))
    # Only explicitly optional fields with complete public metadata may be
    # deferred. Unknown field identities are not silently treated as optional.
    metadata = public.get("fields")
    # The inspector caps its required-field summary. Compare the complete
    # visible metadata against that summary so a truncated or corrupted list
    # never becomes an apparently review-ready form.
    valid_fields = [
        x for x in metadata
        if isinstance(x, dict) and isinstance(x.get("name"), str)
        and x["name"].strip() and type(x.get("required")) is bool
    ] if isinstance(metadata, list) else []
    field_names = [x["name"] for x in valid_fields]
    required_from_fields = {x["name"] for x in valid_fields if x["required"]}
    valid_required = [
        x["name"] for x in required
        if isinstance(x, dict) and isinstance(x.get("name"), str)
        and x["name"].strip()
    ] if isinstance(required, list) else []
    reviewed_radio_duplicate = _reviewed_radio_group(url, metadata, required)
    metadata_complete = (
        not partial_wizard
        and not document_metadata_incomplete
        and isinstance(metadata, list) and bool(metadata)
        and len(valid_fields) == len(metadata)
        and (len(set(field_names)) == len(field_names) or reviewed_radio_duplicate)
        and isinstance(required, list)
        and len(valid_required) == len(required)
        and (len(set(valid_required)) == len(valid_required) or reviewed_radio_duplicate)
        and set(valid_required) == required_from_fields
        and type(unknown) is int and unknown == 0
    )
    known_optional = {
        x["name"] for x in metadata
        if isinstance(x,dict) and isinstance(x.get("name"),str)
        and x.get("required") is False
    } if metadata_complete else set()
    optional_missing = [x for x in missing if x in known_optional and x not in required_names]
    unresolved_missing = [x for x in missing if x not in optional_missing]
    public["draft_verification"]["optional_missing_field_names"] = optional_missing
    public["draft_verification"]["unresolved_missing_field_names"] = unresolved_missing
    public["full_form_readiness"] = {
        "required_field_names_missing":pending_required,
        "required_document_names_missing":required_documents,
        "document_metadata_incomplete":document_metadata_incomplete,
        "unidentified_required_count":unknown if isinstance(unknown,int) and unknown>=0 else None,
        "metadata_complete":metadata_complete,
        "full_form_verified":False
    }
    required_scopes = summary.get("required_approval_scopes") or []
    if not isinstance(required_scopes, list):
        required_scopes = []
    # Never confuse a typed value with a submitted/persisted application.
    if public.get("source_access_blocked"):
        stage = "source_access_blocked"
    elif public.get("challenge_detected"):
        stage = "human_challenge_required"
    elif not public.get("application_form_visible"):
        stage = "interactive_form_or_login_required"
    elif partial_wizard:
        stage = "interactive_form_or_login_required"
    elif public.get("consent_or_captcha_present") or required_scopes:
        stage = "owner_authorization_required"
    elif fields and (pending_required or not metadata_complete or unresolved_missing or len(filled) != len(fields)):
        stage = "draft_partial_not_submitted"
    elif fields:
        stage = "draft_filled_not_submitted"
    elif not metadata_complete:
        stage = "incomplete_form_metadata"
    elif pending_required:
        # A visible form is NOT ready for final review while required fields
        # remain empty, even if no draft was requested from this endpoint.
        stage = "required_fields_unfilled"
    else:
        stage = "form_ready_for_owner_review"

    if draft_source is not None:
        public["draft_source"] = draft_source
    public["workflow_schema"] = "sjm-own-executor-workflow-v1"
    public["workflow_stage"] = stage
    public["workflow_steps"] = [
        {"step": "source", "status": "checked", "proof": "exact_allowlisted_https_path"},
        {"step": "investigate", "status": "checked" if public.get("listing_visible") else "needs_review"},
        {"step": "form", "status": "inspected" if public.get("application_form_visible") else "blocked"},
        {"step": "fill", "status": ("draft_verified_offline" if fields and not missing else
            "draft_partial_not_submitted" if fields else "not_requested_or_unavailable"),
         "field_names": filled, "missing_field_names": missing},
        {"step": "authorization", "status": "owner_review_required",
         "scopes": required_scopes},
        {"step": "submit", "status": "not_executed"},
        {"step": "receipt", "status": "not_available"}
    ]
    public["next_action"] = (
        "skip_blocked_source_and_continue" if stage == "source_access_blocked"
        else "inspect_remaining_wizard_steps" if partial_wizard and stage == "interactive_form_or_login_required"
        else "owner_login_or_challenge" if stage in (
            "human_challenge_required", "interactive_form_or_login_required")
        # Consent review is never the NEXT action while a required or
        # incomplete form is still unresolved. Stage can still record that
        # a separate owner authorization will be necessary later.
        else "resolve_remaining_required_fields" if fields and (pending_required or unresolved_missing)
        else "inspect_complete_form_metadata" if not metadata_complete
        else "prepare_required_fields_for_owner_review" if pending_required
        else "review_terms_and_authorize_specific_case" if stage == "owner_authorization_required"
        else "review_optional_fields_before_submission" if optional_missing
        else "review_form_and_authorize_submission"
    )
    public["external_submission"] = False
    public["completion_verified"] = False
    public["submitted"] = False
    return public
