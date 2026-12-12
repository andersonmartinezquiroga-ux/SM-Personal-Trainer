"""Raw HTTP response parsing for the isolated MacroDroid receipt fixture.

Draft contract, not an importable macro definition. Never performs network or
phone actions and does not use credentials. Reuse PingReceiptLab for decisions.
"""
import json
from threading import Lock

from kairos_receipt_lab import PingReceiptLab, Receipt

_RESPONSE_LIMIT = 8192


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _reject_constant(wire):
    raise ValueError("Nonstandard JSON constant")


def decode_response(status, body):
    """Return a JSON object only from the current successful bounded response."""
    if type(status) is not int or status != 200 or type(body) is not bytes or not 1 <= len(body) <= _RESPONSE_LIMIT:
        return None
    try:
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object,
                             parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return None
    return payload if type(payload) is dict else None


class MacroReceiptFixture:
    """Project typed poll and ACK evidence using the existing receipt receiver."""

    def __init__(self, lane="fixture-kairos-02"):
        self._receipts = PingReceiptLab(lane)
        self._active = {}
        self._lock = Lock()

    def poll(self, lane, status, body):
        with self._lock:
            receipt = self._receipts.receive(lane, status, decode_response(status, body))
            if receipt.ack_fixture() is not None:
                self._active[receipt.command_id] = receipt
            return receipt

    def ack(self, lane, request_receipt, status, body):
        # The receiver must have emitted a request; do not trust an ID from the
        # ACK body or apply ACK data from an unrelated/previous request.
        if not isinstance(request_receipt, Receipt) or request_receipt.ack_fixture() is None:
            return Receipt("ack_not_verified")
        with self._lock:
            command_id = request_receipt.command_id
            if self._active.get(command_id) is not request_receipt:
                return Receipt("ack_not_verified")
            result = self._receipts.apply_ack_fixture(lane, command_id, status, decode_response(status, body))
            if result.status == "fixture_ack_confirmed":
                self._active.pop(command_id)
            return result
