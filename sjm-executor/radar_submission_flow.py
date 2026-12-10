"""Join the existing one-time attempt to a verifiable official receipt writer."""
from radar_submission_guard import SingleAttempt
from official_receipt_writer_contract import (
    ReceiptContractError,
    ReceiptWriterUnavailable,
    ReceiptWriteUncertain,
    build_official_receipt_payload,
    persist_official_receipt,
    verify_official_receipt_readback,
    CASE_KEY, APPLICATION_URL, ROLE_LABEL, SUBMIT_ENDPOINT,
)


def prepare_reserved_attempt(*, endpoint, opening, case_key, application_url,
                             form_verified, adapter_verified, preexisting_receipt,
                             revalidate, reserve):
    if (form_verified is not True or adapter_verified is not True
            or preexisting_receipt is not False
            or endpoint != SUBMIT_ENDPOINT
            or case_key != CASE_KEY or application_url != APPLICATION_URL
            or opening != ROLE_LABEL):
        raise ValueError("form_adapter_exact_case_or_receipt_gate_denied")
    if revalidate() is not True:
        raise ValueError("owner_review_not_verified")
    # The exact case+URL reservation is durable and single-use. If its reply is
    # lost, the caller must stop; it must not ask for another reservation.
    claim = reserve()
    guard = SingleAttempt(endpoint, claim, opening,
                          case_key=case_key, application_url=application_url)
    if not guard.arm(owner_review=True, preexisting_receipt=False):
        raise ValueError("attempt_not_armed")
    return guard


def finalize_attempt(guard, *, attempt_started_at, received_at,
                     portal_http_status, outgoing_post_count,
                     fresh_visible_receipt, receipt_opening, receipt_marker,
                     receipt_text, employer_reference,
                     writer=persist_official_receipt):
    """Observe portal receipt, then attempt one private write; never resubmit.

    submitted remains the portal outcome. official_receipt_recorded and
    ready_for_followup become true only after exact database readback.
    """
    result = guard.outcome(fresh_visible_receipt=fresh_visible_receipt,
                           receipt_opening=receipt_opening)
    result.update({
        "portal_receipt_observed": result.get("submitted") is True,
        "official_receipt_recorded": False,
        "ready_for_followup": False,
        "receipt_writeback_verified": False,
        "receipt_storage_state": "not_verified",
        "automatic_retry_allowed": False,
    })
    if result.get("submitted") is not True:
        return result

    try:
        payload = build_official_receipt_payload(
            claim_id=guard.claim,
            case_key=guard.case_key,
            application_url=guard.application_url,
            role_label=guard.opening,
            attempt_started_at=attempt_started_at,
            received_at=received_at,
            portal_http_status=portal_http_status,
            outgoing_post_count=outgoing_post_count,
            receipt_marker=receipt_marker,
            receipt_text=receipt_text,
            employer_reference=employer_reference,
        )
    except ReceiptContractError as exc:
        result["receipt_storage_state"] = "evidence_incomplete"
        result["receipt_storage_reason"] = str(exc)
        return result

    try:
        # Exactly one writer call. Ambiguous responses are reconciled read-only;
        # neither this writer nor the external application submit is retried.
        response = writer(payload)
        verify_official_receipt_readback(payload, response)
    except ReceiptWriterUnavailable:
        result["receipt_storage_state"] = "writer_unavailable"
        result["receipt_storage_reason"] = "private_authorized_writer_not_deployed"
        return result
    except ReceiptWriteUncertain:
        result["receipt_storage_state"] = "write_uncertain"
        result["receipt_storage_reason"] = "reconcile_by_exact_claim_case_url_without_resubmitting"
        return result
    except Exception:
        result["receipt_storage_state"] = "write_uncertain"
        result["receipt_storage_reason"] = "writer_failed_closed_no_retry"
        return result

    result.update({
        "official_receipt_recorded": True,
        "ready_for_followup": True,
        "receipt_writeback_verified": True,
        "receipt_storage_state": "verified",
    })
    return result
