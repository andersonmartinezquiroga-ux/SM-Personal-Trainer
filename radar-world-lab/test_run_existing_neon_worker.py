from run_existing_neon_worker import execute, configuration

class Cursor:
    def __init__(self,db):self.db=db
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,sql,args=None):self.db.calls.append((sql,args))
    def fetchone(self):
        if self.db.calls[-1][0]=="SELECT current_user":return (self.db.role,)
        return self.db.rows.pop(0)
class DB:
    def __init__(self):self.rows=[("task-id","owner","synthetic intent","radar",True,"running",11),(True,)];self.calls=[];self.closed=False;self.rollbacks=0;self.role="ia360_lab_planner_writer"
    def cursor(self):return Cursor(self)
    def commit(self):pass
    def rollback(self):self.rollbacks+=1
    def close(self):self.closed=True

def test():
    env={"RADAR_LAB_DATABASE_URL":"postgresql://user:fake@lab.example/neondb",
         "RADAR_LAB_OWNER_ID":"owner","RADAR_LAB_ENABLE":"1",
         "RADAR_LAB_BRANCH_VERIFIED":"br-long-poetry-aw1aojd0"}
    db=DB()
    result=execute(env,lambda url,**kwargs:db)
    assert db.closed and result["worked"] and result["persisted"]
    assert result["submitted"] is False and result["receipt"] is None
    assert result["status"]=="needs_approval" and len(db.calls)==3
    assert db.calls[2][1][3]==11
    for key in ("RADAR_LAB_ENABLE","RADAR_LAB_OWNER_ID","RADAR_LAB_DATABASE_URL","RADAR_LAB_BRANCH_VERIFIED"):
        bad=dict(env);bad.pop(key)
        try:configuration(bad)
        except ValueError:pass
        else:raise AssertionError("missing safety configuration allowed")
    # Configuration failures must never attempt a database connection.
    attempts=[]
    for key in ("RADAR_LAB_ENABLE","RADAR_LAB_BRANCH_VERIFIED"):
        bad=dict(env);bad[key]="wrong"
        try:execute(bad,lambda *a,**kw:attempts.append((a,kw)))
        except ValueError:pass
        else:raise AssertionError("unsafe configuration reached connection")
    assert not attempts
    admin=DB()
    admin.role="neondb_owner"
    try:execute(env,lambda url,**kwargs:admin)
    except RuntimeError as exc:assert str(exc)=="restricted_neon_writer_identity_required"
    else:raise AssertionError("admin account allowed to claim tasks")
    assert admin.closed and len(admin.calls)==1 and admin.rollbacks==1
    failed=DB()
    failed.rows[-1]=(False,)
    try:execute(env,lambda url,**kwargs:failed)
    except RuntimeError as exc:assert str(exc)=="fenced_completion_not_persisted"
    else:raise AssertionError("failed fenced completion was silently accepted")
    assert failed.closed and failed.rollbacks==1
    return "opt-in Neon worker: PASS"

if __name__=="__main__":print(test())
