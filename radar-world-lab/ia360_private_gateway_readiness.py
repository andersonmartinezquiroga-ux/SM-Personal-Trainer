"""Read-only deployment readiness checks for private IA360 lab gateway.

Never reads secrets, opens network connections, modifies roles or deploys.
The host supplies presence flags and verified, non-sensitive identifiers.
"""
import re

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def assess_private_gateway_config(config):
    """Report missing safe prerequisites, without printing credentials."""
    if not isinstance(config, dict):
        return {"ready": False, "missing": ["server_configuration"]}
    required = (
        "private_server_only", "supabase_project_matches_ui",
        "supabase_getuser_enabled", "supabase_allowed_user_id_configured",
        "neon_writer_connection_configured", "neon_writer_role_preflight_passed",
        "lab_owner_matches_worker", "external_execution_disabled",
        "approval_required", "receipt_recovery_enabled"
    )
    missing = [key for key in required if config.get(key) is not True]
    # Explicit fail-closed default; do not infer a secure deployment from CI.
    return {"ready": not missing, "missing": missing,
            "live_end_to_end_verified": False}


def validate_verified_user_id(user_id):
    """Optional format guard for a Supabase Auth UUID; no user lookup."""
    return isinstance(user_id, str) and _UUID.fullmatch(user_id) is not None
