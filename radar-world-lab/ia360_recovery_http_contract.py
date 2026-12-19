"""Fail-closed HTTP semantics for IA360 lab receipt recovery.

No authentication, network, DB writes, or task retries occur here.
The gateway must validate the session before calling this function.
"""
from ia360_resume_contract import present_receipt

def recovery_response(*, authenticated, dependency_available, receipt=None):
    if authenticated is not True:
        return {"http_status":401,"body":{"error":"session_required","resubmit":False}}
    if dependency_available is not True:
        return {"http_status":503,"body":{"error":"receipt_temporarily_unavailable","resubmit":False}}
    if not isinstance(receipt,dict):
        return {"http_status":503,"body":{"error":"receipt_temporarily_unavailable","resubmit":False}}
    result=present_receipt(receipt)
    if result["state"]=="not_found":
        return {"http_status":404,"body":result}
    return {"http_status":200,"body":result}
