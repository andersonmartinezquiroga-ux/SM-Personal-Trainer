"""SJM public application preflight classification.

Read-only form metadata -> authorization requirements. This module neither
handles applicant data nor creates a submission capability.
"""
import re
from urllib.parse import urlparse

ADAPTERS = {
    'job-boards.greenhouse.io': 'greenhouse_exact_listing_readonly',
    'job-boards.eu.greenhouse.io': 'greenhouse_exact_listing_readonly',
    'freelancer.ypai.ai': 'ypai_colombia',
    'jobs.lever.co': 'lever',
    'jobs.ashbyhq.com': 'ashby',
    'community.transperfect.com': 'transperfect_listing',
    'www.workana.com': 'workana_listing',
    'myvirtualtrainer.co': 'partner_listing',
    'skulearn.com': 'skulearn_coach_form_readonly',
    'wellonis.com': 'wellonis_partner_signup_readonly',
    'www.wellonis.com': 'wellonis_partner_signup_readonly',
    'www.jobbers.io': 'jobbers_partner_signup_readonly',
    'jobbers.io': 'jobbers_partner_signup_readonly',
    'www.careers-page.com': 'mobidea_careers_listing_readonly',
    'www.instruimos.com': 'instruimos_public_jobs_readonly',
    'www.magneto365.com': 'magneto_listing_readonly',
    # Exact public job path separately restricted in applicant.py; READ-ONLY.
    'agentify.teamtailor.com': 'teamtailor_listing',
}
PHONE = re.compile(r'\b(phone|telephone|tel[eé]fono|celular|mobile|whatsapp)\b', re.I)
CV = re.compile(r'\b(cv|resume|r[eé]sum[eé]|curriculum|curr[ií]culo|hoja de vida)\b', re.I)
LEGAL = re.compile(r'\b(consent|consentimiento|privacy|privacidad|terms|t[eé]rminos|policy|pol[ií]tica|data protection|protecci[oó]n de datos|authorization|autorizaci[oó]n|agreement)\b', re.I)


# One shared, explicitly synthetic identity for the YPAI Speech offline fixture.
# This is deliberately distinct from every live radar/application case key.
YPAI_SPEECH_SYNTHETIC_CASE_ID = "synthetic:ypai-speech:conversational-speech-contributor-co:v1"
YPAI_SPEECH_SYNTHETIC_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
YPAI_SPEECH_SYNTHETIC_FIELDS = (
    {"name": "name", "type": "text", "label": "Full name", "required": True},
    {"name": "email", "type": "email", "label": "Email", "required": True},
    {"name": "consent", "type": "checkbox",
     "label": "I consent to YPAI processing my application for this role", "required": True},
    {"name": "cv", "type": "file", "label": "CV (optional)", "required": False},
)



YPAI_SPEECH_SYNTHETIC_HTML = """<!doctype html>
<html><head><title>Conversational Speech Contributor, Colombia | YPAI Jobs</title></head>
<body>
  <button type="button" id="apply">Apply now</button>
  <form id="application" hidden>
    <label>Full name <input name="name" type="text" required></label>
    <label>Email <input name="email" type="email" required></label>
    <label><input name="consent" type="checkbox" required>
      I consent to YPAI processing my application for this role</label>
    <label>CV (optional) <input name="cv" type="file" accept=".pdf,.doc,.docx"></label>
    <button type="submit">Submit application</button>
  </form>
  <script>
    document.getElementById("apply").addEventListener("click", () => {
      document.getElementById("application").hidden = false;
    });
  </script>
</body></html>"""


def application_surface(groups, *, login_link=False, personal_access=False, challenge=False, allow_hidden=False):
    """Select exactly one application form by its own fields, not page-wide inputs."""
    if challenge:
        return 'requires_human_challenge', None
    if personal_access:
        return 'personal_access_required', None
    candidates = []
    for index, fields in enumerate(groups):
        usable = [f for f in fields if isinstance(f, dict)
                  and f.get('enabled') is True and (allow_hidden or f.get('visible') is True)
                  and f.get('type') not in ('hidden', 'password', 'search', 'submit', 'button')]
        names = {re.sub(r'[^a-z0-9]', '', str(f.get('name', '')).lower()) for f in usable}
        email = any(f.get('type') == 'email' or 'email' in str(f.get('name', '')).lower()
                    or 'correo' in str(f.get('name', '')).lower() for f in usable)
        identity = bool(names & {'name','fullname','firstname','lastname','givenname','familyname',
                                 'nombre','nombres','apellido','apellidos','nombrecompleto',
                                 'applicantname','candidatefullname','candidatename'})
        resume = any(f.get('type') == 'file' and CV.search(str(f.get('name',''))+' '+str(f.get('label','')))
                     for f in usable)
        # A newsletter/contact form may also have name and email. Require
        # job-specific evidence: CV, explicit application consent, or ATS
        # question/identity fields (as observed on YPAI and Greenhouse).
        application_signal = resume or any(
            re.search(r'\b(application|applying|postulaci[oó]n|candidatura)\b',
                      str(f.get('label','')), re.I)
            or str(f.get('name','')).startswith('question_')
            for f in usable
        )
        if email and (identity or resume) and application_signal:
            candidates.append(index)
    if len(candidates) == 1:
        return 'exact_application_surface', candidates[0]
    if len(candidates) > 1:
        return 'ambiguous_application_surface', None
    return ('personal_access_required' if login_link else 'no_application_surface'), None


def classify_application_form(url, fields, *, challenge=False, source_blocked=False, form_visible=False, required_cv_hint=False, personal_access=False):
    """Summarize public labels/types only. Never infer approval or submit."""
    host = urlparse(url).hostname or ''
    adapter = ADAPTERS.get(host, 'unsupported')
    # This public wizard is multistep; its first DOM snapshot is not a
    # complete listing form. Match the exact public route, never account
    # or publication endpoints. No draft fill or submission is enabled.
    parsed = urlparse(url)
    tusclases = (parsed.scheme == 'https'
                 and parsed.netloc == 'www.tusclases.co'
                 and parsed.path.rstrip('/') == '/anunciarse/profesor-particular'
                 and not parsed.query and not parsed.fragment)
    if tusclases:
        adapter = 'tusclases_teacher_wizard_readonly'
    fields = fields if isinstance(fields, list) else []
    inspected = []
    for field in fields[:45]:
        if not isinstance(field, dict):
            continue
        name = str(field.get('name') or '')[:90]
        typ = str(field.get('type') or '').lower()[:32]
        label = str(field.get('label') or '')[:120]
        inspected.append((typ, name, label, field.get('required') is True))
    # A required legal-consent checkbox may mention phone or CV but is NOT
    # itself a phone or CV field. Identify the actual input, not nearby text.
    required_phone = any(
        req and typ not in ('checkbox', 'radio', 'hidden') and
        (typ == 'tel' or PHONE.search(name + ' ' + label))
        for typ, name, label, req in inspected
    )
    required_cv = any(
        req and typ not in ('checkbox', 'radio', 'hidden') and
        ('_systemfield_resume' in name.lower() or CV.search(name) or
         (typ == 'file' and CV.search(label)))
        for typ, name, label, req in inspected
    )
    # Lever may hide a mandatory CV upload behind a custom widget.
    # Only accept an explicit, public-page mandatory-label hint.
    required_cv = bool(required_cv or (adapter == 'lever' and required_cv_hint is True))
    file_upload = any(typ == 'file' for typ, _, _, _ in inspected) or (
        adapter == 'lever' and required_cv_hint is True
    )
    legal_consent = any((typ == 'checkbox' or req) and LEGAL.search(name + ' ' + label)
                        for typ, name, label, req in inspected)
    unknown_required_checkbox = any(typ in ('checkbox', 'radio') and req for typ, _, _, req in inspected)
    incomplete_metadata = len(fields) > 45 or any(not isinstance(field, dict) for field in fields)
    legal_review = bool(legal_consent or unknown_required_checkbox)
    if source_blocked:
        state = 'source_access_blocked'
    elif challenge:
        state = 'requires_human_challenge'
    elif personal_access:
        state = 'personal_access_required'
    elif adapter == 'unsupported':
        state = 'unsupported_source'
    elif tusclases:
        state = 'needs_interactive_form_inspection'
    elif incomplete_metadata or not form_visible or not inspected:
        state = 'needs_interactive_form_inspection'
    elif required_phone or required_cv or legal_review:
        state = 'needs_specific_authorization'
    else:
        state = 'needs_eligibility_and_terms_review'
    return {
        'adapter': adapter,
        'preflight_state': state,
        'visible_field_count': len(inspected),
        'required_phone': required_phone,
        'required_cv': required_cv,
        'file_upload_present': file_upload,
        'legal_consent_review_required': legal_review,
        'required_approval_scopes': [
            x for x, enabled in (
                ('phone', required_phone),
                ('cv', required_cv),
                ('terms_or_privacy', legal_review),
            ) if enabled
        ],
        'submitted': False,
        'automatic_submission_enabled': False,
    }


def build_ypai_speech_synthetic_fixture(case_id, url):
    """Build shared local metadata only; never opens the YPAI portal or fills data."""
    if (case_id != YPAI_SPEECH_SYNTHETIC_CASE_ID
            or url != YPAI_SPEECH_SYNTHETIC_URL):
        raise ValueError("ypai_speech_synthetic_fixture_identity_mismatch")
    fields = [dict(item) for item in YPAI_SPEECH_SYNTHETIC_FIELDS]
    required_fields = [{"name": item["name"]} for item in fields if item["required"]]
    summary = classify_application_form(url, fields, form_visible=True)
    return {
        "fixture_identity": {
            "case_id": YPAI_SPEECH_SYNTHETIC_CASE_ID,
            "url": YPAI_SPEECH_SYNTHETIC_URL,
            "synthetic": True,
        },
        "url": YPAI_SPEECH_SYNTHETIC_URL,
        "submitted": False,
        "external_submission": False,
        "listing_visible": True,
        "application_form_visible": True,
        "source_access_blocked": False,
        "challenge_detected": False,
        "personal_access_required": False,
        "consent_or_captcha_present": True,
        "adapter_summary": summary,
        "fields": fields,
        "required_fields": required_fields,
        "unidentified_required_count": 0,
        "document_requirements": [{"field_name": "cv", "required": False}],
        "required_file_upload": False,
        "filled_field_names": [],
        "draft_offline": False,
    }
