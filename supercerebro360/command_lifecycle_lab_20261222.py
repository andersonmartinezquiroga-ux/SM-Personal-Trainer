"""Offline command lifecycle prototype; no external calls or database writes."""
from dataclasses import dataclass
from hashlib import sha256
import json

@dataclass(frozen=True)
class Command:
    command_id: str
    correlation_id: str
    actor: str
    payload: dict

def fingerprint(command):
    if not command.command_id or not command.correlation_id or not command.actor:
        raise ValueError("missing command identity")
    body = {"command_id": command.command_id, "correlation_id": command.correlation_id,
            "actor": command.actor, "payload": command.payload}
    return sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

class InMemoryLabQueue:
    """Idempotent, isolated lab queue; never represents real remote execution."""
    def __init__(self):
        self._commands = {}
        self._receipts = {}

    def submit(self, command):
        digest = fingerprint(command)
        previous = self._commands.get(command.command_id)
        if previous is not None and previous[1] != digest:
            raise ValueError("command_id collision")
        if previous is None:
            self._commands[command.command_id] = (command, digest)
            self._receipts[command.command_id] = {"command_id": command.command_id,
                                                   "correlation_id": command.correlation_id,
                                                   "status": "accepted", "fingerprint": digest}
        return dict(self._receipts[command.command_id])

    def mark_blocked(self, command_id, reason):
        if command_id not in self._commands:
            raise KeyError(command_id)
        if not reason:
            raise ValueError("reason required")
        self._receipts[command_id] = {**self._receipts[command_id],
                                      "status": "blocked", "reason": reason}
        return dict(self._receipts[command_id])
