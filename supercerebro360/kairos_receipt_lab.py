"""Lab-only receiver for the WORK 051 Floot/MacroDroid PING contract.

This module never calls endpoints, executes device actions, or reads credentials.
The caller injects synthetic POST results; receipt is never physical confirmation.
"""
from dataclasses import dataclass
from hashlib import sha256
import re
from threading import Lock


_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", re.ASCII)


@dataclass(frozen=True)
class Receipt:
    status: str
    command_id: str | None = None
    notify_once_in_lab: bool = False
    physical_verified: bool = False

    def ack_fixture(self):
        if self.status not in ("pending_receipt", "retry_receipt"):
            return None
        return {"commandId": self.command_id, "result": "received"}


class PingReceiptLab:
    """One synthetic device lane, bounded replay protection for a lab process."""

    def __init__(self, lane="fixture-kairos-02", max_pending_ids=128):
        if not isinstance(lane, str) or not _ID.fullmatch(lane):
            raise ValueError("invalid fixture lane")
        if type(max_pending_ids) is not int or not 1 <= max_pending_ids <= 128:
            raise ValueError("invalid receipt limit")
        self._lane = lane
        self._limit = max_pending_ids
        self._records = {}
        self._lock = Lock()

    def receive(self, lane, status_code, payload):
        if lane != self._lane:
            return Receipt("wrong_lane")
        if type(status_code) is not int or status_code != 200 or type(payload) is not dict:
            return Receipt("not_verified")
        if payload.get("ok") is not True or payload.get("connected") is not True:
            return Receipt("not_verified")
        notify, command = payload.get("shouldNotify"), payload.get("command")
        if notify is False and command is None:
            return Receipt("no_command")
        if notify is not True or type(command) is not dict:
            return Receipt("not_verified")
        if set(command) != {"type", "id", "message"} or command.get("type") != "ping":
            return Receipt("not_verified")
        command_id, message = command.get("id"), command.get("message")
        if (not isinstance(command_id, str) or not _ID.fullmatch(command_id)
                or not isinstance(message, str) or not 1 <= len(message.strip()) <= 512
                or len(message) > 512):
            return Receipt("not_verified")
        try:
            digest = sha256(message.encode('utf-8')).digest()
        except UnicodeError:
            return Receipt("not_verified")
        with self._lock:
            if command_id in self._records:
                prev_digest, confirmed = self._records[command_id]
                if digest != prev_digest:
                    return Receipt("conflicting_replay")
                return Receipt("duplicate_confirmed" if confirmed else "retry_receipt", command_id)
            if len(self._records) >= self._limit:
                return Receipt("receipt_capacity")
            self._records[command_id] = (digest, False)
            return Receipt("pending_receipt", command_id, notify_once_in_lab=True)

    def apply_ack_fixture(self, lane, command_id, status_code, payload):
        if lane != self._lane:
            return Receipt("wrong_lane")
        if not isinstance(command_id, str) or not _ID.fullmatch(command_id):
            return Receipt("not_verified")
        with self._lock:
            if command_id not in self._records:
                return Receipt("unknown_receipt")
            digest, confirmed = self._records[command_id]
            if confirmed:
                return Receipt("duplicate_confirmed", command_id)
            if (type(status_code) is not int or status_code != 200 or type(payload) is not dict
                    or payload.get("ok") is not True or payload.get("acknowledged") is not True):
                return Receipt("ack_not_verified", command_id)
            self._records[command_id] = (digest, True)
            return Receipt("fixture_ack_confirmed", command_id)
