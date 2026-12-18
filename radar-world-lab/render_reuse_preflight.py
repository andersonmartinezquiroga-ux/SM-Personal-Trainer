"""Preflight for reusing an existing Render service without exposing secrets.

Checks names only, never values; no deploy or external requests.
"""
REQUIRED=frozenset({"RADAR_LAB_ENABLE","RADAR_LAB_OWNER_ID","RADAR_LAB_DATABASE_URL"})
def assess(existing_keys, service_branch, code_branch, runtime, existing_service=True):
    keys=set(existing_keys)
    missing=sorted(REQUIRED-keys)
    blockers=[]
    if missing: blockers.append("missing_worker_environment_keys")
    if service_branch!=code_branch: blockers.append("service_branch_does_not_contain_worker")
    if runtime!="python": blockers.append("worker_runtime_not_python")
    if not existing_service: blockers.append("new_service_not_authorized")
    return {"deploy_ready":not blockers,"blockers":blockers,"missing_keys":missing,
            "production_changed":False,"deployment_triggered":False}

def test():
    actual=assess({"DATABASE_URL","PILOT_NEON_READONLY"},"lab/sjm-work-neon-readonly-20261216",
        "lab/ia360-work-autonomo-1812","node")
    assert not actual["deploy_ready"] and len(actual["blockers"])==3
    good=assess(REQUIRED,"lab/ia360-work-autonomo-1812",
        "lab/ia360-work-autonomo-1812","python")
    assert good["deploy_ready"]
    return "Render reuse preflight: PASS"

if __name__=="__main__":print(test())
