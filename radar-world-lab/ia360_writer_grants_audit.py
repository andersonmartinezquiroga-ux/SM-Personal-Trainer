"""Read-only SQL inspection for existing IA360 laboratory writer grants.

Run only with an authorized database inspector; no role or table changes.
The role must be exactly the restricted planner writer and have no UPDATE,
DELETE or TRUNCATE privileges on the task queue.
"""
SQL = """
SELECT
  r.rolname AS writer_role,
  r.rolcanlogin AS can_login,
  r.rolsuper AS is_superuser,
  r.rolcreaterole AS can_create_role,
  r.rolcreatedb AS can_create_database,
  has_table_privilege(r.oid, 'public.ia360_superbrain_tasks_lab', 'SELECT') AS can_select,
  has_table_privilege(r.oid, 'public.ia360_superbrain_tasks_lab', 'INSERT') AS can_insert,
  has_table_privilege(r.oid, 'public.ia360_superbrain_tasks_lab', 'UPDATE') AS can_update,
  has_table_privilege(r.oid, 'public.ia360_superbrain_tasks_lab', 'DELETE') AS can_delete,
  has_table_privilege(r.oid, 'public.ia360_superbrain_tasks_lab', 'TRUNCATE') AS can_truncate
FROM pg_roles r
WHERE r.rolname = 'ia360_lab_planner_writer'
"""


def evaluate_writer_grants(rows):
    if not isinstance(rows, list) or len(rows) != 1:
        return {"ready": False, "reason": "writer_role_missing_or_ambiguous"}
    r = rows[0]
    required = ("can_login", "can_select", "can_insert")
    forbidden = ("is_superuser", "can_create_role", "can_create_database",
                 "can_update", "can_delete", "can_truncate")
    ok = (r.get("writer_role") == "ia360_lab_planner_writer"
          and all(r.get(key) is True for key in required)
          and all(r.get(key) is False for key in forbidden))
    return {"ready": ok, "reason": "restricted_writer_grants_verified" if ok
            else "restricted_writer_grants_not_verified"}
