"""One-shot server-side adapter for the Speech read-only readiness RPC.

This module does not create a Supabase client or open a network connection.
The caller must inject a server-side, authenticated, one-shot RPC function.
Never import this module into browser, mobile, desktop, or other public clients.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from speech_readiness_contract import (
    CONTRACT,
    PRODUCTION_CASE_KEY,
    PRODUCTION_URL,
    validate_speech_readiness_envelope,
)

RPC_FUNCTION = "sjm_c360_speech_readiness_bridge_v1"
_MIN_SECRET_LENGTH = 25
_MAX_SECRET_LENGTH = 512
_DIGEST = re.compile(r"^[a-f0-9]{64}$")


def _blocked(reason: str) -> dict[str, Any]:
    return {
        "contract": CONTRACT,
        "decision": "deny",
        "status": "blocked",
        "reason": reason,
        "failed_checks": [],
        "case_key": PRODUCTION_CASE_KEY,
        "official_url": PRODUCTION_URL,
        "readiness_verified": False,
        "reservation_performed": False,
        "external_submission": False,
        "claim_allowed": False,
        "submit_allowed": False,
    }

def make_supabase_rpc_call_once(server_supabase_client):
    """Adapt an existing server-only supabase-py client to the one-shot contract.

    The client must already be initialized inside a trusted backend with
    server-only credentials. This adapter allows only the fixed Speech
    readiness RPC and exactly its two reviewed parameters.
    """
    rpc_method = getattr(server_supabase_client, "rpc", None)
    if not callable(rpc_method):
        raise TypeError("server_supabase_client_rpc_unavailable")

    def call_once(function_name: str, params: dict[str, str]):
        if function_name != RPC_FUNCTION:
            raise ValueError("speech_rpc_function_not_allowlisted")
        if not isinstance(params, dict) or set(params) != {
            "p_secret", "p_identity_digest"
        }:
            raise ValueError("speech_rpc_parameters_not_allowlisted")
        response = rpc_method(function_name, params).execute()
        error = getattr(response, "error", None)
        if error is not None:
            raise RuntimeError("speech_readiness_rpc_failed")
        return getattr(response, "data", None)

    return call_once


def speech_readiness_preflight_once(
    server_rpc_call_once: Callable[[str, dict[str, str]], Any],
    identity_digest: str,
    server_secret: str,
) -> dict[str, Any]:
    """Call exactly one fixed RPC and validate its read-only response.

    identity_digest must come from the authenticated, owner-reviewed Speech
    identity workflow. This module deliberately does not derive it from name,
    email, or other personal data.

    server_rpc_call_once must use a server-only Supabase client, execute one
    RPC without automatic retries, and return the decoded JSON object. It must
    never be exposed through a public endpoint or run in a browser/mobile app.

    The only request parameters are the Vault-backed server secret and the
    opaque identity digest. Case key and official URL are pinned by the DB core.
    This function never calls a claim function, receipt writer, browser, or
    employer endpoint. A positive result is preflight only.
    """
    if not callable(server_rpc_call_once):
        return _blocked("server_rpc_transport_unavailable")
    if not isinstance(identity_digest, str) or not _DIGEST.fullmatch(identity_digest):
        return _blocked("identity_digest_invalid")
    if (
        not isinstance(server_secret, str)
        or not _MIN_SECRET_LENGTH <= len(server_secret) <= _MAX_SECRET_LENGTH
        or "\n" in server_secret
        or "\r" in server_secret
    ):
        return _blocked("server_credential_unavailable")

    params = {
        "p_secret": server_secret,
        "p_identity_digest": identity_digest,
    }
    try:
        # Exactly one invocation. No retry on timeout, exception, or ambiguity.
        envelope = server_rpc_call_once(RPC_FUNCTION, params)
    except Exception:
        return _blocked("readiness_rpc_unavailable_no_retry")

    validated = validate_speech_readiness_envelope(envelope)
    if validated.get("decision") != "preflight_passed_no_reservation":
        return validated
    if (
        validated.get("claim_allowed") is not False
        or validated.get("submit_allowed") is not False
        or validated.get("reservation_performed") is not False
        or validated.get("external_submission") is not False
    ):
        return _blocked("readiness_response_side_effect_contract_failed")
    return validated
