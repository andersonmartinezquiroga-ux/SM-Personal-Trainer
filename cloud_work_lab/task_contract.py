"""SJM 360 durable task contract (laboratory only).

This module deliberately does not connect to production or execute actions.
Use a transactional Postgres store for cloud deployment; do not store private
tasks in GitHub's public repository.
"""
from dataclasses import dataclass
from enum import Enum
from uuid import UUID

class Status(str, Enum):
    QUEUED = "queued"
    LEASED = "leased"
    SUCCEEDED = "succeeded"
    RETRY_WAIT = "retry_wait"
    FAILED = "failed"
    APPROVAL_REQUIRED = "approval_required"

@dataclass(frozen=True)
class Task:
    id: UUID
    owner_id: str
    kind: str
    idempotency_key: str
    payload_ref: str
    status: Status = Status.QUEUED
    attempt: int = 0
    max_attempts: int = 3

    def __post_init__(self):
        if not self.owner_id or not self.kind or not self.idempotency_key:
            raise ValueError("Missing required task identity")
        if not 1 <= self.max_attempts <= 10 or self.attempt < 0:
            raise ValueError("Invalid retry bounds")

# API contract (authenticated, owner-scoped):
# POST /v1/tasks -> {id,status}; Idempotency-Key required
# GET /v1/tasks/{id} -> {id,status,attempt,result_ref}
# POST /v1/tasks/{id}/approve -> owner authorization with audit event
# Worker: claim using SELECT ... FOR UPDATE SKIP LOCKED,
# set lease_expires_at and fencing_token; heartbeat lease.
# Reclaim expired leases; verify fencing token before finalizing.
# UNIQUE(owner_id,idempotency_key); unique result per task+attempt.
# All external writes require explicit per-action approval and replay guard.
# Radar integration only via authorized task kind and scoped token.
