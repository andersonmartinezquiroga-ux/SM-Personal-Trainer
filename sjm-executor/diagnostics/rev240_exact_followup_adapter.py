"""Isolated adapter for the exact receipt-reader response and Chat 8.

The injected callback is a trusted, exact read only. This adapter does not
retrieve the mailbox, construct durable writer verification, or write events.
"""
import re
from uuid import UUID

if __package__:
    from .rev240_deployed_receipt_followup import (
        APPLICATION_URL, CASE_KEY, FollowupBlocked, consume_deployed_receipt_followup,
        validate_deployed_receipt_readback, consume_durable_receipt_followup,
    )
else:
    from rev240_deployed_receipt_followup import (
        APPLICATION_URL, CASE_KEY, FollowupBlocked, consume_deployed_receipt_followup,
        validate_deployed_receipt_readback, consume_durable_receipt_followup,
    )


def _read_bound(read_exact, claim_id, message_id, identity_adapter):
    """Read the exact bundle once and bind its dedupe check to this message."""
    try:
        if str(UUID(claim_id)) != claim_id:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise FollowupBlocked("exact_reader_invalid_claim_id") from None
    if not isinstance(message_id, str) or not re.fullmatch(r"[0-9a-f]{16}", message_id):
        raise FollowupBlocked("exact_reader_invalid_message_id")
    if not callable(read_exact) or identity_adapter is None:
        raise FollowupBlocked("exact_reader_unavailable")
    try:
        bundle = read_exact(claim_id, CASE_KEY, APPLICATION_URL, message_id)
    except Exception:
        raise FollowupBlocked("exact_reader_unavailable") from None
    if not isinstance(bundle, dict) or bundle.get("ok") is not True:
        raise FollowupBlocked("exact_reader_denied")
    if bundle.get("checked_message_id") != message_id:
        raise FollowupBlocked("exact_reader_checked_message_mismatch")
    if not isinstance(bundle.get("existing_events"), list):
        raise FollowupBlocked("exact_reader_missing_dedupe")
    if validate_deployed_receipt_readback(bundle)["claim_id"] != claim_id:
        raise FollowupBlocked("exact_reader_claim_mismatch")
    return bundle


def resume_exact_reader(read_exact, claim_id, message_id, identity_adapter):
    """Only the trusted internal reader may supply the persisted bundle."""
    bundle = _read_bound(read_exact, claim_id, message_id, identity_adapter)
    return consume_durable_receipt_followup(bundle, message_id, identity_adapter)


def consume_exact_reader(read_exact, claim_id, message_id, writer_summary, identity_adapter):
    bundle = _read_bound(read_exact, claim_id, message_id, identity_adapter)
    return consume_deployed_receipt_followup(
        bundle, writer_summary, message_id, identity_adapter, bundle["existing_events"]
    )
