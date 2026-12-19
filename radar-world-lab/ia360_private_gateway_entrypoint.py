"""Optional standalone IA360 private lab gateway entrypoint.

No network listener is created until all required host configuration is present.
This must NOT replace the existing Render worker's startup command. The host
must independently enforce TLS, allowed origins and private access.
"""
import os

REQUIRED = (
    "IA360_LAB_DATABASE_URL",
    "IA360_SUPABASE_URL",
    "IA360_SUPABASE_PUBLISHABLE_KEY",
    "IA360_SUPABASE_ALLOWED_USER_ID",
    "IA360_LAB_OWNER_ID",
    "IA360_PRIVATE_UI_ORIGIN",
)


def configured_application(env=None):
    env = os.environ if env is None else env
    missing = [key for key in REQUIRED if not env.get(key)]
    if missing:
        raise RuntimeError("private_gateway_configuration_incomplete:" + ",".join(missing))
    if env.get("IA360_PRIVATE_GATEWAY_ENABLED") != "true":
        raise PermissionError("private_gateway_disabled")
    # Reject unverified private hosting and mismatched auth before any DB access.
    prerequisites = (
        "IA360_PRIVATE_HOST_VERIFIED", "IA360_UI_AUTH_MATCH_VERIFIED",
        "IA360_OWNER_MATCH_VERIFIED", "IA360_EXTERNAL_ACTIONS_DISABLED",
        "IA360_APPROVAL_REQUIRED",
    )
    if any(env.get(key) != "true" for key in prerequisites):
        raise PermissionError("private_gateway_host_not_verified")
    # Verify the restricted writer against Neon with a read-only SQL preflight.
    from ia360_private_app_composition import assemble_private_lab_app
    from ia360_writer_preflight import writer_preflight
    import psycopg
    with psycopg.connect(env["IA360_LAB_DATABASE_URL"]) as check_connection:
        role_check = writer_preflight(check_connection,
                                      env["IA360_LAB_OWNER_ID"],
                                      env["IA360_LAB_OWNER_ID"])
    if role_check.get("ready") is not True:
        raise PermissionError("restricted_writer_preflight_failed")
    flags = {
        "private_server_only": env.get("IA360_PRIVATE_HOST_VERIFIED") == "true",
        "supabase_project_matches_ui": env.get("IA360_UI_AUTH_MATCH_VERIFIED") == "true",
        "supabase_getuser_enabled": True,
        "supabase_allowed_user_id_configured": True,
        "neon_writer_connection_configured": True,
        "neon_writer_role_preflight_passed": True,
        "lab_owner_matches_worker": env.get("IA360_OWNER_MATCH_VERIFIED") == "true",
        "external_execution_disabled": env.get("IA360_EXTERNAL_ACTIONS_DISABLED") == "true",
        "approval_required": env.get("IA360_APPROVAL_REQUIRED") == "true",
        "receipt_recovery_enabled": True,
    }
    # Every actual request also repeats writer_preflight after user auth.
    # This startup probe is read-only and never enables external actions.
    return assemble_private_lab_app(
        flags, lambda: psycopg.connect(env["IA360_LAB_DATABASE_URL"]),
        env["IA360_SUPABASE_URL"], env["IA360_SUPABASE_PUBLISHABLE_KEY"],
        env["IA360_SUPABASE_ALLOWED_USER_ID"], env["IA360_LAB_OWNER_ID"],
        allowed_origin=env["IA360_PRIVATE_UI_ORIGIN"])


if __name__ == "__main__":
    configured_application()
    raise RuntimeError("private_listener_not_configured")
