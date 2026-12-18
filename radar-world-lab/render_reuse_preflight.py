"""Fail-closed preflight for an EXISTING isolated Render laboratory service.

No secret values, network calls, deployments, or permission changes.
A key-name inventory is never proof of database scope or authorization.
"""
REQUIRED=frozenset({"RADAR_LAB_ENABLE","RADAR_LAB_OWNER_ID","RADAR_LAB_DATABASE_URL"})
def assess(existing_keys, service_branch, code_branch, runtime, existing_service=True,
           isolated_lab_verified=False, database_branch_verified=False,
           writer_permission_verified=False, writer_login_verified=False,
           function_execution_verified=False, enable_value_verified=False,
           runtime_dependencies_verified=False):
    keys=set(existing_keys)
    missing=sorted(REQUIRED-keys)
    blockers=[]
    if missing: blockers.append("missing_worker_environment_keys")
    if service_branch!=code_branch: blockers.append("service_branch_does_not_contain_worker")
    if runtime!="python": blockers.append("worker_runtime_not_python")
    if not existing_service: blockers.append("new_service_not_authorized")
    if not isolated_lab_verified: blockers.append("isolated_lab_not_verified")
    if not database_branch_verified: blockers.append("database_branch_not_verified")
    if not writer_permission_verified: blockers.append("database_writer_not_verified")
    if not writer_login_verified: blockers.append("database_writer_login_not_verified")
    if not function_execution_verified: blockers.append("database_functions_not_executable_by_worker")
    if not enable_value_verified: blockers.append("explicit_enable_not_verified")
    if not runtime_dependencies_verified: blockers.append("runtime_dependencies_not_verified")
    return {"deploy_ready":not blockers,"blockers":blockers,"missing_keys":missing,
            "production_changed":False,"deployment_triggered":False}

def test():
    actual=assess({"DATABASE_URL","PILOT_NEON_READONLY"},"lab/sjm-work-neon-readonly-20261216",
        "lab/ia360-work-autonomo-1812","node")
    assert not actual["deploy_ready"] and len(actual["blockers"])==10
    keys_only=assess(REQUIRED,"lab/ia360-work-autonomo-1812",
        "lab/ia360-work-autonomo-1812","python")
    assert not keys_only["deploy_ready"] and "database_branch_not_verified" in keys_only["blockers"]
    verified=assess(REQUIRED,"lab/ia360-work-autonomo-1812",
        "lab/ia360-work-autonomo-1812","python",isolated_lab_verified=True,
        database_branch_verified=True,writer_permission_verified=True,writer_login_verified=True,
        function_execution_verified=True,enable_value_verified=True,runtime_dependencies_verified=True)
    assert verified["deploy_ready"] and not verified["blockers"]
    assert not assess(REQUIRED,"lab/ia360-work-autonomo-1812",
        "lab/ia360-work-autonomo-1812","python",existing_service=False,
        isolated_lab_verified=True,database_branch_verified=True,
        writer_permission_verified=True,writer_login_verified=True,
        function_execution_verified=True,enable_value_verified=True,
        runtime_dependencies_verified=True)["deploy_ready"]
    return "Render reuse fail-closed preflight: PASS"

if __name__=="__main__":print(test())
