"""Fail-closed intake contract for IA360 -> Radar lab task queue.

This module validates a request; it never opens a DB or dispatches external work.
The authenticated gateway must supply verified_owner from its session, not the client.
"""
import hashlib
import json

def prepare_task(payload, verified_owner):
    if (not isinstance(payload, dict) or not isinstance(verified_owner, str)
            or verified_owner != verified_owner.strip() or not verified_owner
            or len(verified_owner)>128
            or any(ord(ch)<33 or ord(ch)==127 for ch in verified_owner)):
        raise ValueError("authenticated_owner_required")
    if set(payload) != {"specialist", "intent", "idempotency_key"}:
        raise ValueError("strict_payload_required")
    if payload["specialist"] != "radar":
        raise ValueError("radar_only")
    intent=payload["intent"]
    key=payload["idempotency_key"]
    if not isinstance(intent,str) or not 1<=len(intent)<=2000 or any(ord(c)<32 for c in intent):
        raise ValueError("invalid_intent")
    if not isinstance(key,str) or not 8<=len(key)<=128 or not all(c.isascii() and (c.isalnum() or c in "-_") for c in key):
        raise ValueError("invalid_idempotency_key")
    digest=hashlib.sha256((verified_owner+"|"+key).encode("utf-8")).hexdigest()
    return {"owner_id":verified_owner,"idempotency_hash":digest,"intent":intent,
            "specialist":"radar","approval_required":True,"status":"queued"}

# Only the gateway, after authentication, may execute this parameterized SQL.
# Never accept owner_id, status, or approval_required from a client request.
INSERT_SQL = """INSERT INTO public.ia360_superbrain_tasks_lab
(id,owner_id,idempotency_hash,intent,specialist,approval_required,status)
VALUES (gen_random_uuid(),%(owner_id)s,%(idempotency_hash)s,%(intent)s,%(specialist)s,
%(approval_required)s,%(status)s)
ON CONFLICT (owner_id,idempotency_hash) DO NOTHING RETURNING id"""
