"""Offline adapter regression: checks SQL parameterization and fencing."""
from neon_adapter import claim_one, finish_one, prepare_only

class Cursor:
    def __init__(self, db): self.db=db
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def execute(self, sql, params):
        assert "%s" in sql
        assert isinstance(params, tuple)
        self.db.calls.append((sql,params))
    def fetchone(self): return self.db.rows.pop(0)

class DB:
    def __init__(self, rows): self.rows=list(rows);self.calls=[];self.commits=0;self.rollbacks=0
    def cursor(self): return Cursor(self)
    def commit(self): self.commits+=1
    def rollback(self): self.rollbacks+=1

def test():
    db=DB([("uuid-1","owner","search","radar",True,"running",3),(True,)])
    r=prepare_only(db,"owner","worker")
    assert r["worked"] and r["persisted"]
    assert r["status"]=="needs_approval" and r["submitted"] is False
    assert r["receipt"] is None
    assert db.calls[0][1]==("owner","worker",120)
    assert "ia360_claim_radar_task_lab" in db.calls[0][0]
    assert db.calls[1][1][3]==3
    assert db.commits==2
    db2=DB([None])
    assert claim_one(db2,"owner","worker") is None
    try:
        finish_one(db2,{"id":"x","owner_id":"owner","lease_token":1},"worker","submitted")
    except ValueError: pass
    else: raise AssertionError("unsafe terminal status accepted")
    for invalid in [("uuid-2","other-owner","search","radar",False,"running",1),
                    ("uuid-3","owner","search","radar",False,"queued",1),
                    ("uuid-4","owner","search","radar",False,"running",0)]:
        invalid_db=DB([invalid])
        try: claim_one(invalid_db,"owner","worker")
        except RuntimeError as exc: assert str(exc)=="invalid_claim_scope_or_fencing"
        else: raise AssertionError("unsafe claim accepted")
        assert invalid_db.commits==0 and invalid_db.rollbacks==1
    foreign=DB([("uuid-5","owner","search","kairos",False,"running",1)])
    try: claim_one(foreign,"owner","worker")
    except RuntimeError as exc: assert str(exc)=="non_radar_task_claim_rolled_back"
    else: raise AssertionError("other specialist lease committed")
    assert foreign.commits==0 and foreign.rollbacks==1
    rejected=DB([(False,)])
    assert finish_one(rejected,{"id":"x","owner_id":"owner","lease_token":1},
                      "worker","needs_approval") is False
    assert rejected.rollbacks==1 and rejected.commits==0
    return {"status":"passed","checks":15}

if __name__=="__main__":
    print(test())
