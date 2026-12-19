"""Read a persistent lab receipt after session reopening; no writes or external actions."""
import uuid

def read_authenticated_receipt(connection, task_id, session_owner, configured_lab_owner):
    if not isinstance(configured_lab_owner,str) or not configured_lab_owner or session_owner != configured_lab_owner:
        raise PermissionError("lab_owner_mismatch")
    try:
        task_uuid=str(uuid.UUID(task_id))
    except (ValueError,TypeError,AttributeError):
        raise ValueError("invalid_task_id")
    with connection.cursor() as cur:
        cur.execute("""SELECT id,status,attempt_count,lease_token,result_ref,error_code
                       FROM public.ia360_superbrain_tasks_lab
                       WHERE id=%s AND owner_id=%s""",(task_uuid,session_owner))
        row=cur.fetchone()
    if row is None:
        return {"state":"not_found"}
    return {"id":str(row[0]),"state":row[1],"attempt_count":row[2],
            "lease_token":row[3],"result_ref":row[4],"error_code":row[5]}
