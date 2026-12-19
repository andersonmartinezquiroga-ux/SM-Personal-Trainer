"""Read a persistent lab receipt after session reopening; no writes or external actions."""
import uuid

def read_authenticated_receipt(connection, task_id, session_owner, configured_lab_owner):
    if (not isinstance(configured_lab_owner, str) or not configured_lab_owner\n            or not isinstance(session_owner, str) or not session_owner\n            or session_owner != configured_lab_owner):
        raise PermissionError("lab_owner_mismatch")
    try:
        task_uuid=str(uuid.UUID(task_id))
    except (ValueError,TypeError,AttributeError):
        raise ValueError("invalid_task_id")
    # Never expose worker lease tokens to a user-facing receipt. They are
    # execution capabilities, not receipt metadata.
    with connection.cursor() as cur:
        cur.execute("""SELECT id,status,attempt_count,result_ref,error_code
                       FROM public.ia360_superbrain_tasks_lab
                       WHERE id=%s AND owner_id=%s""",(task_uuid,session_owner))
        row=cur.fetchone()
    if row is None:
        return {"state":"not_found"}
    return {"id":str(row[0]),"state":row[1],"attempt_count":row[2],
            "result_ref":row[3],"error_code":row[4]}
