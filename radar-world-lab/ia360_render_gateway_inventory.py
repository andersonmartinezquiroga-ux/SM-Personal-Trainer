"""Read-only inventory of existing Render service configuration keys.

Only key *names* are accepted. This never reads or logs secret values.
A worker with a database URL is not evidence of a private HTTP intake.
"""
REQUIRED_GATEWAY_KEYS = frozenset({
    "IA360_SUPABASE_URL", "IA360_SUPABASE_ANON_KEY",
    "IA360_ALLOWED_USER_ID", "IA360_LAB_WRITER_DATABASE_URL",
    "IA360_LAB_OWNER_ID", "IA360_PRIVATE_ORIGIN",
})


def inspect_render_gateway_keys(worker_keys, reader_keys):
    if not isinstance(worker_keys, (list, tuple, set)) or not isinstance(reader_keys, (list, tuple, set)):
        return {"ready": False, "reason": "invalid_key_inventory"}
    if not all(isinstance(key, str) for key in (*worker_keys, *reader_keys)):
        return {"ready": False, "reason": "invalid_key_inventory"}
    worker = set(worker_keys)
    reader = set(reader_keys)
    missing = sorted(REQUIRED_GATEWAY_KEYS - (worker | reader))
    # A mix of keys across two services cannot make either one ready.
    return {
        "ready": False,
        "reason": "no_verified_private_intake_deployment",
        "worker_has_database_config": "RADAR_LAB_DATABASE_URL" in worker,
        "reader_has_database_config": "DATABASE_URL" in reader,
        "missing_gateway_key_names": missing,
        "requires_single_host_verification": True,
    }
