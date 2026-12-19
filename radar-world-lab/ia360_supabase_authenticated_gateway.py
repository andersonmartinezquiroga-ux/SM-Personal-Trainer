"""Compose existing Supabase Auth verification with private IA360 lab boundary.

This module does not expose HTTP, read secrets, connect to Neon or execute
external actions. A trusted host supplies its server-side configuration.
"""
from ia360_supabase_auth_getuser import make_supabase_get_user
from ia360_supabase_session_adapter import make_session_verifier
from ia360_private_session_boundary import (
    submit_from_verified_session, read_from_verified_session
)


def make_authenticated_lab_gateway(project_url, publishable_key,
                                   allowed_user_id, lab_owner, *,
                                   opener=None):
    """Return intake/readback closures; require exact verified Supabase user."""
    get_user = make_supabase_get_user(
        project_url, publishable_key, opener=opener
    )
    verifier = make_session_verifier(get_user, allowed_user_id, lab_owner)

    def submit(connection, request, payload):
        return submit_from_verified_session(
            connection, request, payload, verifier, lab_owner
        )

    def read(connection, request, task_id):
        return read_from_verified_session(
            connection, request, task_id, verifier, lab_owner
        )

    return submit, read
