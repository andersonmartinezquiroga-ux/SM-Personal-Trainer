"""Integrate reviewed form, exact adapter and durable authorization before one attempt.
No network I/O here. Callbacks belong to the existing trusted server adapter.
"""
from radar_submission_guard import SingleAttempt


def prepare_reserved_attempt(*, endpoint, opening, form_verified, adapter_verified,
                             preexisting_receipt, revalidate, reserve):
    if (form_verified is not True or adapter_verified is not True
            or preexisting_receipt is not False
            or endpoint != 'https://freelancer.ypai.ai/api/jobs/apply'):
        raise ValueError("form_adapter_or_receipt_gate_denied")
    if revalidate() is not True:
        raise ValueError("owner_review_not_verified")
    # This must be a durable, atomic, single-use backend claim.
    # A lost reply is NOT permission to reserve again.
    claim = reserve()
    guard = SingleAttempt(endpoint, claim, opening)
    if not guard.arm(owner_review=True, preexisting_receipt=False):
        raise ValueError("attempt_not_armed")
    return guard


def finalize_attempt(guard, *, fresh_visible_receipt, receipt_opening, save_receipt):
    result = guard.outcome(fresh_visible_receipt=fresh_visible_receipt,
                           receipt_opening=receipt_opening)
    if result["submitted"] is True:
        try:
            # The sink must acknowledge storage; on ambiguity never retry a send.
            saved = save_receipt({"claim_id": str(guard.claim),
                                  "opening": guard.opening})
            if saved is not True:
                raise ValueError("receipt_sink_not_confirmed")
        except Exception:
            return {"submitted": None, "automatic_retry_allowed": False,
                    "receipt_saved": False}
        result["receipt_saved"] = True
    else:
        result["receipt_saved"] = False
    return result
