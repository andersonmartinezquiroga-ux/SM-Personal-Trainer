"""Radar Mundial SJM — núcleo de admisión seguro (laboratorio, sin envíos).
Ejecutar pruebas: python radar_admission.py --self-test
Entrada: JSON por stdin con opportunity, expediente, authorization.
Salida: decisión JSON; nunca envía mensajes ni modifica producción.
"""
import hashlib
import json
import sys
from datetime import date, datetime, timezone

REQUIRED = ("source_url", "organization", "opportunity_id", "kind", "deadline")
KINDS = {"paid_work", "client", "contract", "sponsorship", "grant", "donation", "prize"}
STAGES = ("discovered", "verified", "prepared", "authorized", "submitted", "acknowledged", "follow_up", "closed")

def assess(payload):
    o = payload.get("opportunity") or {}
    missing = [k for k in REQUIRED if not str(o.get(k, "")).strip()]
    if missing:
        return {"decision": "blocked", "reason": "missing_fields", "fields": missing}
    if o["kind"] not in KINDS:
        return {"decision": "rejected", "reason": "not_a_direct_benefit"}
    if o.get("requires_payment") is not False or o.get("total_cost_cop") != 0:
        return {"decision": "blocked", "reason": "zero_cost_not_verified"}
    if o.get("eligible_colombia") is not True:
        return {"decision": "blocked", "reason": "colombia_eligibility_not_verified"}
    try:
        deadline = date.fromisoformat(o["deadline"])
    except (TypeError, ValueError):
        return {"decision": "blocked", "reason": "invalid_deadline"}
    if deadline < datetime.now(timezone.utc).date():
        return {"decision": "rejected", "reason": "expired"}
    key_data = [str(o["organization"]).casefold().strip(), str(o["opportunity_id"]).casefold().strip()]
    key = hashlib.sha256("|".join(key_data).encode("utf-8")).hexdigest()
    if key in set(payload.get("existing_keys") or []):
        return {"decision": "rejected", "reason": "duplicate", "key": key}
    result = {"decision": "prepare", "stage": "verified", "key": key,
              "next_action": "prepare_application_and_verify_required_documents"}
    authorization = payload.get("authorization") or {}
    if authorization.get("scope") == key and authorization.get("approved") is True:
        result.update(decision="ready_for_submission", stage="authorized",
                      next_action="use_approved_channel_then_store_real_receipt")
    return result

def self_test():
    future = "2099-01-01"
    o = dict(source_url="https://example.org/call", organization="Example",
             opportunity_id="X1", kind="paid_work", deadline=future,
             requires_payment=False, total_cost_cop=0, eligible_colombia=True)
    good = assess({"opportunity": o})
    assert good["decision"] == "prepare"
    assert assess({"opportunity": o, "existing_keys": [good["key"]]})["reason"] == "duplicate"
    assert assess({"opportunity": {**o, "requires_payment": True}})["decision"] == "blocked"
    assert assess({"opportunity": {**o, "kind": "training"}})["decision"] == "rejected"
    assert assess({"opportunity": {**o, "eligible_colombia": None}})["decision"] == "blocked"
    assert assess({"opportunity": o, "authorization": {"scope": good["key"], "approved": True}})["decision"] == "ready_for_submission"
    assert assess({"opportunity": {**o, "deadline": "2020-01-01"}})["reason"] == "expired"
    return {"tests": 7, "status": "passed"}

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        print(json.dumps(self_test()))
    else:
        try:
            print(json.dumps(assess(json.load(sys.stdin)), ensure_ascii=False))
        except (ValueError, TypeError) as exc:
            print(json.dumps({"decision": "blocked", "reason": "invalid_json", "detail": str(exc)}))
            sys.exit(2)
