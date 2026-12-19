"""Fail-closed assembly for the private IA360 WSGI lab gateway.

No environment reads, listener, deployment or network call occurs here.
The host must separately enforce TLS, private routing and origin policy.
"""
from ia360_private_gateway_readiness import assess_private_gateway_config
from ia360_supabase_authenticated_gateway import make_authenticated_lab_gateway
from ia360_private_wsgi_app import make_private_wsgi_app
from ia360_writer_preflight import writer_preflight
from ia360_supabase_auth_getuser import make_supabase_get_user
from ia360_supabase_session_adapter import make_session_verifier


def assemble_private_lab_app(readiness, connection_factory, project_url,
                             publishable_key, allowed_user_id, lab_owner, *,
                             opener=None, allowed_origin=None):
    assessment = assess_private_gateway_config(readiness)
    if not assessment["ready"]:
        raise PermissionError("private_lab_gateway_not_ready")
    if not callable(connection_factory):
        raise ValueError("restricted_connection_factory_required")
    if not all(isinstance(v, str) and v.strip() for v in
               (project_url, publishable_key, allowed_user_id, lab_owner)):
        raise ValueError("private_gateway_config_missing")
    submit, read = make_authenticated_lab_gateway(
        project_url, publishable_key, allowed_user_id, lab_owner, opener=opener)
    def verified_connection_factory():
        connection = connection_factory()
        try:
            result = writer_preflight(connection, lab_owner, lab_owner)
            if result.get("ready") is not True:
                raise PermissionError("restricted_writer_role_required")
            return connection
        except BaseException:
            close = getattr(connection, "close", None)
            if callable(close):
                close()
            raise

    verifier = make_session_verifier(
        make_supabase_get_user(project_url, publishable_key, opener=opener),
        allowed_user_id, lab_owner)
    return make_private_wsgi_app(verified_connection_factory, submit, read,
                                 verify_session=verifier, allowed_origin=allowed_origin)
